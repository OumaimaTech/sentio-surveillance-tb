"""
ETL Pipeline — Sentio TB Tanger
Excel (2023/2024/2025) >> PostgreSQL schéma en étoile
"""

import os
import sys
import pandas as pd
import numpy as np
from datetime import date
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

load_dotenv()

COL_DATE       = "Date de diagnostic"
COL_ANNEE      = "Année de diagnostic"
COL_GENRE      = "Sexe"
COL_DOB        = "Date de naissance"
COL_AGE        = "Âge (années)"
COL_TRANCHE    = "Tranche d'âge"
COL_CENTRE     = "Centre de santé de rattachement"
COL_SITE       = "Site de la maladie"
COL_TYPE_PULM  = "Type de TB pulmonaire"
COL_SITE_EXTRA = "Site extra-pulmonaire"
COL_TEP        = "TEP multifocale"
COL_ANTECEDENT = "Antécédent de traitement"
COL_COMMUNE    = "_commune"   # colonne calculée à partir du centre

# ── Centre de santé >> commune ────────────────────────────────────────────────
from referentiel_centres import CENTRES


def centre_vers_commune(nom_centre):
    if pd.isna(nom_centre):
        return "Non spécifié"
    nom = str(nom_centre).strip()
    return CENTRES[nom][0] if nom in CENTRES else "Non spécifié"


NOMS_MOIS = {
    1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
    5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août",
    9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre",
}

JOURS_SEMAINE = {
    0: "Lundi", 1: "Mardi", 2: "Mercredi", 3: "Jeudi",
    4: "Vendredi", 5: "Samedi", 6: "Dimanche",
}


def get_engine():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL manquant dans .env")
    return create_engine(url)


# ── Calcul de la tranche d'âge ─────────────────────────────────────────────────
def tranche_age(age):
    if pd.isna(age):
        return None
    age = int(age)
    if age < 15:   return "0-14"
    if age < 25:   return "15-24"
    if age < 45:   return "25-44"
    if age < 65:   return "45-64"
    return "65+"


# ── Correction encodage colonnes (Latin-1 >> UTF-8) ────────────────────────────
def corriger_encodage_colonnes(df):
    nouvelles_colonnes = []
    for col in df.columns:
        try:
            nouvelles_colonnes.append(col.encode('latin-1').decode('utf-8'))
        except Exception:
            nouvelles_colonnes.append(col)
    df.columns = nouvelles_colonnes
    return df


# ── Lecture du fichier Excel ───────────────────────────────────────────────────
def lire_excel(chemin_fichier):
    print(f"Lecture de {chemin_fichier} ...")
    feuilles = pd.read_excel(chemin_fichier, sheet_name=None)
    dfs = []
    for nom_feuille, df in feuilles.items():
        df = corriger_encodage_colonnes(df)
        # Nouveau format : colonne "Année de diagnostic"
        if COL_ANNEE in df.columns:
            df["annee_source"] = pd.to_numeric(df[COL_ANNEE], errors="coerce")
        else:
            try:
                df["annee_source"] = int(str(nom_feuille).strip())
            except ValueError:
                df["annee_source"] = None
        dfs.append(df)
    donnees = pd.concat(dfs, ignore_index=True)
    print(f"  >> {len(donnees)} lignes chargées")
    return donnees


# ── Nettoyage de base ──────────────────────────────────────────────────────────
def nettoyer(df):
    df[COL_DATE]  = pd.to_datetime(df[COL_DATE],  errors="coerce")
    df[COL_DOB]   = pd.to_datetime(df[COL_DOB],   errors="coerce")
    df[COL_GENRE] = df[COL_GENRE].str.strip().replace({"Femme": "Féminin", "Masculin": "Masculin"})

    # Déduire la commune officielle depuis le centre de santé
    df[COL_COMMUNE] = df[COL_CENTRE].apply(centre_vers_commune)
    communes = df[COL_COMMUNE].nunique()
    print(f"  >> {communes} communes/quartiers distincts détectés")

    # Utiliser l'âge pré-calculé du fichier
    df["age_calcule"] = pd.to_numeric(df[COL_AGE], errors="coerce")
    # Toujours recalculer avec notre fonction pour garantir le bon format (0-14, 15-24, 25-44, 45-64, 65+)
    df["tranche_calcule"] = df["age_calcule"].apply(tranche_age)

    # Supprimer les lignes sans date de diagnostic
    avant = len(df)
    df = df.dropna(subset=[COL_DATE])
    print(f"  >> {avant - len(df)} lignes sans date supprimées, {len(df)} restantes")
    return df


# ── Chargement de dim_temps ────────────────────────────────────────────────────
def charger_dim_temps(df, engine):
    dates_uniques = df[COL_DATE].dt.date.unique()
    lignes = []
    for d in dates_uniques:
        pd_date = pd.Timestamp(d)
        lignes.append({
            "date_diagnostic": d,
            "annee":           pd_date.year,
            "mois":            pd_date.month,
            "nom_mois":        NOMS_MOIS[pd_date.month],
            "trimestre":       (pd_date.month - 1) // 3 + 1,
            "semaine":         pd_date.isocalendar()[1],
            "jour_semaine":    JOURS_SEMAINE[pd_date.dayofweek],
        })
    dim_df = pd.DataFrame(lignes)

    with engine.connect() as conn:
        for _, row in dim_df.iterrows():
            conn.execute(text("""
                INSERT INTO dim_temps (date_diagnostic, annee, mois, nom_mois, trimestre, semaine, jour_semaine)
                VALUES (:date_diagnostic, :annee, :mois, :nom_mois, :trimestre, :semaine, :jour_semaine)
                ON CONFLICT (date_diagnostic) DO NOTHING
            """), row.to_dict())
        conn.commit()

    print(f"  dim_temps : {len(dim_df)} dates insérées/ignorées")
    return pd.read_sql("SELECT id_temps, date_diagnostic FROM dim_temps", engine)


# ── Chargement de dim_patient ──────────────────────────────────────────────────
def charger_dim_patient(df, engine):
    lignes = []
    for _, row in df.iterrows():
        age = row.get("age_calcule", np.nan)
        lignes.append({
            "genre":          row[COL_GENRE],
            "date_naissance": row[COL_DOB].date() if pd.notna(row[COL_DOB]) else None,
            "age":            int(age) if pd.notna(age) else None,
            "tranche_age":    row.get("tranche_calcule") or tranche_age(age),
        })
    patients_df = pd.DataFrame(lignes)

    with engine.connect() as conn:
        for _, row in patients_df.iterrows():
            conn.execute(text("""
                INSERT INTO dim_patient (genre, date_naissance, age, tranche_age)
                VALUES (:genre, :date_naissance, :age, :tranche_age)
            """), {k: (None if pd.isna(v) else v) for k, v in row.items()})
        conn.commit()

    # Récupérer les IDs dans l'ordre d'insertion
    result = pd.read_sql("SELECT id_patient FROM dim_patient ORDER BY id_patient", engine)
    return result["id_patient"].tolist()


# ── Chargement de dim_lieu ─────────────────────────────────────────────────────
def charger_dim_lieu(df, engine):
    communes = df[COL_COMMUNE].dropna().unique()
    with engine.connect() as conn:
        for commune in communes:
            conn.execute(text("""
                INSERT INTO dim_lieu (commune)
                VALUES (:commune)
                ON CONFLICT (commune) DO NOTHING
            """), {"commune": str(commune).strip()})
        conn.commit()
    print(f"  dim_lieu : {len(communes)} communes insérées/ignorées")
    return pd.read_sql("SELECT id_lieu, commune FROM dim_lieu", engine)


# ── Chargement de dim_centre_sante ────────────────────────────────────────────
def charger_dim_centre_sante(df, engine):
    centres = df[COL_CENTRE].dropna().unique()
    with engine.connect() as conn:
        # Centre par défaut pour les cas sans centre renseigné
        conn.execute(text("""
            INSERT INTO dim_centre_sante (nom_centre, type_centre)
            VALUES ('Centre non spécifié', 'CSU-1')
            ON CONFLICT DO NOTHING
        """))
        for centre in centres:
            centre_str = str(centre).strip()
            if not centre_str or centre_str.lower() == 'nan':
                continue
            if "CSU-1" in centre_str:
                type_c = "CSU-1"
            elif "CSU-2" in centre_str:
                type_c = "CSU-2"
            elif "CSR-1" in centre_str:
                type_c = "CSR-1"
            else:
                type_c = "CSU-1"
            conn.execute(text("""
                INSERT INTO dim_centre_sante (nom_centre, type_centre)
                VALUES (:nom_centre, :type_centre)
                ON CONFLICT DO NOTHING
            """), {"nom_centre": centre_str, "type_centre": type_c})
        conn.commit()
    print(f"  dim_centre_sante : {len(centres)} centres insérés/ignorés")
    return pd.read_sql("SELECT id_centre, nom_centre FROM dim_centre_sante", engine)


# ── Chargement de dim_maladie ──────────────────────────────────────────────────
def charger_dim_maladie(df, engine):
    cols = [COL_SITE, COL_TYPE_PULM, COL_SITE_EXTRA, COL_TEP]
    combos = df[cols].drop_duplicates().fillna("")
    with engine.connect() as conn:
        for _, row in combos.iterrows():
            site = str(row[COL_SITE]).strip() if str(row[COL_SITE]).strip() not in ("", "nan") else "Non spécifié"
            type_pulm  = str(row[COL_TYPE_PULM]).strip()  if str(row[COL_TYPE_PULM]).strip()  not in ("", "nan") else None
            site_extra = str(row[COL_SITE_EXTRA]).strip() if str(row[COL_SITE_EXTRA]).strip() not in ("", "nan") else None
            tep        = str(row[COL_TEP]).strip()        if str(row[COL_TEP]).strip()        not in ("", "nan") else None
            conn.execute(text("""
                INSERT INTO dim_maladie (site_maladie, type_tb_pulmonaire, site_extra_pulmonaire, tep_multifocale)
                VALUES (:site, :type_pulm, :site_extra, :tep)
            """), {"site": site, "type_pulm": type_pulm, "site_extra": site_extra, "tep": tep})
        conn.commit()
    print(f"  dim_maladie : {len(combos)} combinaisons insérées")
    return pd.read_sql(
        "SELECT id_maladie, site_maladie, type_tb_pulmonaire, site_extra_pulmonaire, tep_multifocale FROM dim_maladie",
        engine,
    )


# ── Chargement de dim_antecedents ─────────────────────────────────────────────
def charger_dim_antecedents(engine):
    # S'assurer que toutes les valeurs OMS sont présentes (même après un DELETE)
    valeurs = [
        'Nouveau',
        'Rechute',
        'Traitement après perte de vue',
        'Traitement après échec',
        'Inconnu',
    ]
    with engine.connect() as conn:
        for val in valeurs:
            conn.execute(text("""
                INSERT INTO dim_antecedents (type_antecedent)
                VALUES (:val)
                ON CONFLICT (type_antecedent) DO NOTHING
            """), {"val": val})
        conn.commit()
    return pd.read_sql("SELECT id_antecedent, type_antecedent FROM dim_antecedents", engine)


# ── Chargement de fait_cas_tb ──────────────────────────────────────────────────
def charger_fait_cas_tb(df, engine, ids_patients, dim_temps, dim_lieu, dim_centre, dim_maladie, dim_antecedent):
    print("  Chargement de fait_cas_tb ...")

    # Index de lookup pour la jointure
    temps_idx    = dict(zip(dim_temps["date_diagnostic"].astype(str), dim_temps["id_temps"]))
    lieu_idx     = dict(zip(dim_lieu["commune"], dim_lieu["id_lieu"]))
    centre_idx   = dict(zip(dim_centre["nom_centre"], dim_centre["id_centre"]))
    antec_idx    = dict(zip(dim_antecedent["type_antecedent"], dim_antecedent["id_antecedent"]))

    # Nettoyage commun des valeurs : None / NaN / "nan" / "none" -> "" (chaîne vide).
    # Indispensable car un NaN est "truthy" en Python : `NaN or ""` renvoie NaN,
    # ce qui produisait la chaîne "nan" et cassait la correspondance des clés.
    def _clean(v):
        if v is None:
            return ""
        if isinstance(v, float) and pd.isna(v):
            return ""
        s = str(v).strip()
        return "" if s.lower() in ("nan", "none") else s

    # Lookup dim_maladie par combinaison (mêmes règles de nettoyage des deux côtés)
    def maladie_key(row):
        return (
            _clean(row[COL_SITE]) or "Non spécifié",
            _clean(row[COL_TYPE_PULM]),
            _clean(row[COL_SITE_EXTRA]),
            _clean(row[COL_TEP]),
        )

    maladie_idx = {}
    for _, row in dim_maladie.iterrows():
        k = (
            _clean(row["site_maladie"]) or "Non spécifié",
            _clean(row["type_tb_pulmonaire"]),
            _clean(row["site_extra_pulmonaire"]),
            _clean(row["tep_multifocale"]),
        )
        maladie_idx[k] = row["id_maladie"]

    faits = []
    erreurs = 0
    for i, (_, row) in enumerate(df.iterrows()):
        try:
            date_str   = str(row[COL_DATE].date())
            commune    = str(row[COL_COMMUNE]).strip() if pd.notna(row[COL_COMMUNE]) else ""
            centre_nom = str(row[COL_CENTRE]).strip()  if pd.notna(row[COL_CENTRE])  else ""
            antec_val  = str(row[COL_ANTECEDENT]).strip() if pd.notna(row[COL_ANTECEDENT]) else "Inconnu"

            id_temps      = temps_idx.get(date_str)
            id_lieu       = lieu_idx.get(commune)
            # Centre : fallback sur "Centre non spécifié" si vide
            id_centre     = centre_idx.get(centre_nom) or centre_idx.get("Centre non spécifié")
            id_antecedent = antec_idx.get(antec_val, antec_idx.get("Inconnu"))
            id_maladie    = maladie_idx.get(maladie_key(row))

            if None in (id_temps, id_lieu, id_centre, id_antecedent, id_maladie):
                erreurs += 1
                continue

            faits.append({
                "id_patient":   ids_patients[i],
                "id_temps":     id_temps,
                "id_lieu":      id_lieu,
                "id_centre":    id_centre,
                "id_maladie":   id_maladie,
                "id_antecedent": id_antecedent,
                "annee_source": int(row["annee_source"]) if pd.notna(row["annee_source"]) else 2023,
            })
        except Exception as e:
            erreurs += 1

    if faits:
        faits_df = pd.DataFrame(faits)
        faits_df.to_sql("fait_cas_tb", engine, if_exists="append", index=False)
        print(f"  fait_cas_tb : {len(faits)} faits insérés, {erreurs} erreurs ignorées")
    else:
        print(f"  Aucun fait inséré. {erreurs} erreurs.")


# ── Vider les tables avant chaque import (idempotent) ────────────────────────
def vider_tables(engine):
    """TRUNCATE toutes les tables de données + réinitialise les séquences."""
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM fait_cas_tb"))
        conn.execute(text("DELETE FROM dim_patient"))
        conn.execute(text("DELETE FROM dim_maladie"))
        conn.execute(text("DELETE FROM dim_centre_sante"))
        conn.execute(text("DELETE FROM dim_lieu"))
        conn.execute(text("DELETE FROM dim_temps"))
        conn.execute(text("DELETE FROM dim_antecedents"))
        conn.commit()
    print("  Tables vidées OK")


# ── Point d'entrée principal ───────────────────────────────────────────────────
def run_etl(chemin_fichier):
    engine = get_engine()
    print("Connexion PostgreSQL OK")

    print("\nVidage des tables existantes...")
    vider_tables(engine)

    df = lire_excel(chemin_fichier)
    df = nettoyer(df)

    print("\nChargement des dimensions...")
    dim_temps      = charger_dim_temps(df, engine)
    ids_patients   = charger_dim_patient(df, engine)
    dim_lieu       = charger_dim_lieu(df, engine)
    dim_centre     = charger_dim_centre_sante(df, engine)
    dim_maladie    = charger_dim_maladie(df, engine)
    dim_antecedent = charger_dim_antecedents(engine)

    print("\nChargement de la table des faits...")
    charger_fait_cas_tb(
        df, engine, ids_patients,
        dim_temps, dim_lieu, dim_centre, dim_maladie, dim_antecedent,
    )

    print("\nETL terminé avec succès.")


if __name__ == "__main__":
    fichier = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(__file__), "..", "data", "donnees_tb.xlsx"
    )
    run_etl(fichier)
