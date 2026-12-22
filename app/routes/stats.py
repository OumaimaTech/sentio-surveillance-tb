from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import text
from ..models.database import db
from ..models.kpi_historique import KpiHistorique
from ..config.populations import (
    POPULATION_TANGER_TOTAL, POPULATION_COMMUNES, SOURCE_POPULATION,
)
from datetime import date, timedelta

stats_bp = Blueprint("stats", __name__)


def _engine():
    return db.engine


def _filtre_temps(alias="t"):
    """
    Clause de filtrage temporel PARTAGÉE par les KPI et tous les graphiques :
    même filtre pour tout le tableau de bord (année OU plage de dates).
    Renvoie (liste_conditions, params) à combiner avec d'éventuels autres filtres.
    """
    annee      = request.args.get("annee", type=int)
    date_debut = request.args.get("date_debut", "")
    date_fin   = request.args.get("date_fin", "")
    conds, params = [], {}
    if annee:
        conds.append(f"{alias}.annee = :annee")
        params["annee"] = annee
    if date_debut:
        conds.append(f"{alias}.date_diagnostic >= :date_debut")
        params["date_debut"] = date_debut
    if date_fin:
        conds.append(f"{alias}.date_diagnostic <= :date_fin")
        params["date_fin"] = date_fin
    return conds, params


# ── KPIs globaux ──────────────────────────────────────────────────────────────

@stats_bp.get("/kpis")
@jwt_required()
def kpis():
    annee       = request.args.get("annee", type=int)
    date_debut  = request.args.get("date_debut", "")
    date_fin    = request.args.get("date_fin", "")

    conditions = []
    params     = {}

    if annee:
        conditions.append("t.annee = :annee")
        params["annee"] = annee
    if date_debut:
        conditions.append("t.date_diagnostic >= :date_debut")
        params["date_debut"] = date_debut
    if date_fin:
        conditions.append("t.date_diagnostic <= :date_fin")
        params["date_fin"] = date_fin

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = db.session.execute(text(f"""
        SELECT
            COUNT(f.id_cas)                                  AS total_cas,
            COUNT(CASE WHEN t.annee = 2025 THEN 1 END)       AS cas_2025,
            COUNT(CASE WHEN t.annee = 2024 THEN 1 END)       AS cas_2024,
            COUNT(CASE WHEN t.annee = 2023 THEN 1 END)       AS cas_2023,
            COUNT(DISTINCT f.id_lieu)                        AS nb_communes,
            COUNT(DISTINCT f.id_centre)                      AS nb_centres,
            ROUND(
                100.0 * COUNT(CASE WHEN p.genre = 'Masculin' THEN 1 END)
                / NULLIF(COUNT(f.id_cas), 0), 1
            )                                                AS pct_masculin
        FROM fait_cas_tb f
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        JOIN dim_patient p ON f.id_patient = p.id_patient
        {where}
    """), params).mappings().one()

    resultat = dict(rows)

    # Enregistrement d'un instantané des KPI pour le filtre appliqué.
    # Protégé : si l'écriture échoue, on renvoie quand même les KPI.
    try:
        snapshot = KpiHistorique(
            annee=annee,
            date_debut=date_debut or None,
            date_fin=date_fin or None,
            total_cas=resultat.get("total_cas"),
            nb_communes=resultat.get("nb_communes"),
            nb_centres=resultat.get("nb_centres"),
            pct_masculin=resultat.get("pct_masculin"),
        )
        db.session.add(snapshot)
        db.session.commit()
    except Exception:
        db.session.rollback()

    return jsonify(resultat), 200


# ── Tendance mensuelle ─────────────────────────────────────────────────────────

@stats_bp.get("/mensuel")
@jwt_required()
def mensuel():
    conds, params = _filtre_temps()
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = db.session.execute(text(f"""
        SELECT t.annee, t.mois, t.nom_mois, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps t ON f.id_temps = t.id_temps
        {where}
        GROUP BY t.annee, t.mois, t.nom_mois
        ORDER BY t.annee, t.mois
    """), params).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Cas par commune (top N) ────────────────────────────────────────────────────

@stats_bp.get("/commune")
@jwt_required()
def commune():
    conds, params = _filtre_temps()
    params["limit"] = request.args.get("limit", 15, type=int)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = db.session.execute(text(f"""
        SELECT l.commune, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_lieu  l ON f.id_lieu  = l.id_lieu
        JOIN dim_temps t ON f.id_temps = t.id_temps
        {where}
        GROUP BY l.commune ORDER BY nb_cas DESC LIMIT :limit
    """), params).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Répartition par genre ──────────────────────────────────────────────────────

@stats_bp.get("/genre")
@jwt_required()
def genre():
    conds, params = _filtre_temps()
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = db.session.execute(text(f"""
        SELECT p.genre, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_patient p ON f.id_patient = p.id_patient
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        {where}
        GROUP BY p.genre ORDER BY nb_cas DESC
    """), params).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Répartition par tranche d'âge ─────────────────────────────────────────────

@stats_bp.get("/age")
@jwt_required()
def age():
    conds, params = _filtre_temps()
    conds = ["p.tranche_age IS NOT NULL"] + conds
    where = "WHERE " + " AND ".join(conds)
    rows = db.session.execute(text(f"""
        SELECT p.tranche_age, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_patient p ON f.id_patient = p.id_patient
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        {where}
        GROUP BY p.tranche_age ORDER BY p.tranche_age
    """), params).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Pyramide des âges (âge × sexe) ─────────────────────────────────────────────

@stats_bp.get("/pyramide")
@jwt_required()
def pyramide():
    """Répartition croisée tranche d'âge × genre (pyramide des âges épidémiologique)."""
    conds, params = _filtre_temps()
    conds = ["p.tranche_age IS NOT NULL"] + conds
    where = "WHERE " + " AND ".join(conds)
    rows = db.session.execute(text(f"""
        SELECT p.tranche_age, p.genre, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_patient p ON f.id_patient = p.id_patient
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        {where}
        GROUP BY p.tranche_age, p.genre
        ORDER BY p.tranche_age
    """), params).mappings().all()

    # Pivot : une ligne par tranche, colonnes Masculin / Féminin
    pyr = {}
    for r in rows:
        tr = pyr.setdefault(r["tranche_age"], {"tranche_age": r["tranche_age"],
                                               "masculin": 0, "feminin": 0})
        if r["genre"] == "Masculin":
            tr["masculin"] = int(r["nb_cas"])
        else:
            tr["feminin"] = int(r["nb_cas"])

    return jsonify(sorted(pyr.values(), key=lambda x: x["tranche_age"])), 200


# ── Répartition par type de maladie ───────────────────────────────────────────

@stats_bp.get("/maladie")
@jwt_required()
def maladie():
    conds, params = _filtre_temps()
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = db.session.execute(text(f"""
        SELECT m.site_maladie, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_maladie m ON f.id_maladie = m.id_maladie
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        {where}
        GROUP BY m.site_maladie ORDER BY nb_cas DESC
    """), params).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Répartition par antécédents ────────────────────────────────────────────────

@stats_bp.get("/antecedents")
@jwt_required()
def antecedents():
    conds, params = _filtre_temps()
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = db.session.execute(text(f"""
        SELECT a.type_antecedent, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_antecedents a ON f.id_antecedent = a.id_antecedent
        JOIN dim_temps       t ON f.id_temps       = t.id_temps
        {where}
        GROUP BY a.type_antecedent ORDER BY nb_cas DESC
    """), params).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Cas par centre de santé ────────────────────────────────────────────────────

@stats_bp.get("/centre")
@jwt_required()
def centre():
    rows = db.session.execute(text("""
        SELECT c.nom_centre, c.type_centre, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_centre_sante c ON f.id_centre = c.id_centre
        GROUP BY c.nom_centre, c.type_centre
        ORDER BY nb_cas DESC
    """)).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Cas cette semaine ──────────────────────────────────────────────────────────
@stats_bp.get("/semaine")
@jwt_required()
def semaine():
    today     = date.today()
    lundi     = today - timedelta(days=today.weekday())
    semaine_n = today.isocalendar()[1]
    annee     = today.year

    row = db.session.execute(text("""
        SELECT COUNT(f.id_cas) AS cas_semaine
        FROM fait_cas_tb f
        JOIN dim_temps t ON f.id_temps = t.id_temps
        WHERE t.semaine = :sem AND t.annee = :annee
    """), {"sem": semaine_n, "annee": annee}).mappings().one()

    # Semaine précédente pour comparer
    prev = db.session.execute(text("""
        SELECT COUNT(f.id_cas) AS cas_prev
        FROM fait_cas_tb f
        JOIN dim_temps t ON f.id_temps = t.id_temps
        WHERE t.semaine = :sem AND t.annee = :annee
    """), {"sem": semaine_n - 1, "annee": annee}).mappings().one()

    cas   = int(row["cas_semaine"] or 0)
    avant = int(prev["cas_prev"] or 0)
    delta = cas - avant

    return jsonify({
        "cas_semaine":    cas,
        "semaine_numero": semaine_n,
        "cas_semaine_precedente": avant,
        "delta": delta,
        "tendance": "hausse" if delta > 0 else ("baisse" if delta < 0 else "stable"),
        "debut_semaine": str(lundi),
    }), 200


# ── Alertes actives (communes au-dessus du seuil) ─────────────────────────────
@stats_bp.get("/alertes")
@jwt_required()
def alertes():
    # Moyenne + écart-type hebdomadaires par commune → alerte si > moy + 1.5*std
    rows = db.session.execute(text("""
        WITH hebdo AS (
            SELECT l.commune, t.annee, t.semaine, COUNT(f.id_cas) AS nb_cas
            FROM fait_cas_tb f
            JOIN dim_temps t ON f.id_temps = t.id_temps
            JOIN dim_lieu  l ON f.id_lieu  = l.id_lieu
            GROUP BY l.commune, t.annee, t.semaine
        ),
        stats AS (
            SELECT commune,
                   AVG(nb_cas)              AS moy,
                   STDDEV(nb_cas)           AS std
            FROM hebdo GROUP BY commune
        ),
        derniere AS (
            SELECT commune, nb_cas AS cas_derniere_semaine
            FROM hebdo
            WHERE annee  = (SELECT MAX(annee)  FROM hebdo)
              AND semaine = (SELECT MAX(semaine) FROM hebdo
                             WHERE annee = (SELECT MAX(annee) FROM hebdo))
        )
        SELECT s.commune,
               d.cas_derniere_semaine,
               ROUND(s.moy::numeric, 1)                                AS moyenne_hebdo,
               ROUND(COALESCE(s.std, 0)::numeric, 1)                   AS ecart_type,
               ROUND((s.moy + 1.5 * COALESCE(s.std, 0))::numeric, 1)  AS seuil_alerte,
               CASE
                   WHEN d.cas_derniere_semaine > (s.moy + 1.5 * COALESCE(s.std, 0)) THEN 'critique'
                   WHEN d.cas_derniere_semaine > (s.moy +       COALESCE(s.std, 0)) THEN 'vigilance'
                   ELSE 'normal'
               END AS niveau
        FROM stats s
        JOIN derniere d ON s.commune = d.commune
        ORDER BY d.cas_derniere_semaine DESC
    """)).mappings().all()

    alertes_list = [dict(r) for r in rows if r["niveau"] in ("critique", "vigilance")]
    return jsonify({
        "nb_alertes":  len(alertes_list),
        "nb_critique": sum(1 for a in alertes_list if a["niveau"] == "critique"),
        "nb_vigilance": sum(1 for a in alertes_list if a["niveau"] == "vigilance"),
        "alertes":     alertes_list,
    }), 200


# ── Districts sous surveillance ────────────────────────────────────────────────
@stats_bp.get("/districts")
@jwt_required()
def districts():
    rows = db.session.execute(text("""
        SELECT l.commune AS district,
               COUNT(f.id_cas) AS total_cas,
               COUNT(DISTINCT t.semaine || '-' || t.annee::text) AS nb_semaines_actives
        FROM fait_cas_tb f
        JOIN dim_lieu  l ON f.id_lieu  = l.id_lieu
        JOIN dim_temps t ON f.id_temps = t.id_temps
        GROUP BY l.commune
        HAVING COUNT(f.id_cas) > 10
        ORDER BY total_cas DESC
    """)).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Évaluation des cas (filtrable) ────────────────────────────────────────────
@stats_bp.get("/evaluation")
@jwt_required()
def evaluation():
    periode    = request.args.get("periode", "")
    annee      = request.args.get("annee",      type=int)
    quartier   = request.args.get("quartier",   "")
    jour       = request.args.get("jour", "")
    date_debut = request.args.get("date_debut", "")
    date_fin   = request.args.get("date_fin",   "")

    conditions = []
    params     = {}

    # Filtres cumulables (aucun filtre → tous les enregistrements)
    if periode == "30j":
        conditions.append("t.date_diagnostic >= CURRENT_DATE - INTERVAL '30 days'")
    if annee:
        conditions.append("t.annee = :annee")
        params["annee"] = annee
    if date_debut:
        conditions.append("t.date_diagnostic >= :date_debut")
        params["date_debut"] = date_debut
    if date_fin:
        conditions.append("t.date_diagnostic <= :date_fin")
        params["date_fin"] = date_fin
    if jour:
        conditions.append("t.date_diagnostic::text = :jour")
        params["jour"] = jour
    if quartier:
        conditions.append("l.commune ILIKE :quartier")
        params["quartier"] = f"%{quartier}%"

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = db.session.execute(text(f"""
        SELECT t.date_diagnostic, t.annee, t.nom_mois, t.semaine,
               l.commune, c.nom_centre, m.site_maladie,
               p.genre, p.tranche_age,
               COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps       t ON f.id_temps   = t.id_temps
        JOIN dim_lieu        l ON f.id_lieu    = l.id_lieu
        JOIN dim_centre_sante c ON f.id_centre = c.id_centre
        JOIN dim_maladie     m ON f.id_maladie = m.id_maladie
        JOIN dim_patient     p ON f.id_patient = p.id_patient
        {where}
        GROUP BY t.date_diagnostic, t.annee, t.nom_mois, t.semaine,
                 l.commune, c.nom_centre, m.site_maladie, p.genre, p.tranche_age
        ORDER BY t.date_diagnostic DESC
    """), params).mappings().all()

    return jsonify([dict(r) for r in rows]), 200


# ── Liste des quartiers/communes ───────────────────────────────────────────────
@stats_bp.get("/quartiers")
@jwt_required()
def quartiers():
    rows = db.session.execute(text(
        "SELECT DISTINCT commune FROM dim_lieu ORDER BY commune"
    )).mappings().all()
    return jsonify([r["commune"] for r in rows]), 200


# ── Comparaison annuelle (variation N vs N-1) ─────────────────────────────────
@stats_bp.get("/comparaison-annuelle")
@jwt_required()
def comparaison_annuelle():
    """Retourne total cas par année + variation % vs année précédente."""
    rows = db.session.execute(text("""
        SELECT t.annee, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps t ON f.id_temps = t.id_temps
        GROUP BY t.annee ORDER BY t.annee
    """)).mappings().all()

    data = [dict(r) for r in rows]
    for i, r in enumerate(data):
        if i == 0:
            r["variation_pct"] = None
        else:
            prev = data[i-1]["nb_cas"]
            if prev and prev > 0:
                r["variation_pct"] = round((r["nb_cas"] - prev) / prev * 100, 1)
            else:
                r["variation_pct"] = None
    return jsonify(data), 200


# ── Années disponibles ─────────────────────────────────────────────────────────
@stats_bp.get("/annees")
@jwt_required()
def annees():
    rows = db.session.execute(text(
        "SELECT DISTINCT annee FROM dim_temps ORDER BY annee"
    )).mappings().all()
    return jsonify([r["annee"] for r in rows]), 200


# ── Taux d'incidence pour 100 000 habitants ───────────────────────────────────
# Lecture seule : les cas viennent de la base, les populations d'un fichier de
# référence (app/config/populations.py). Aucune écriture en base.
@stats_bp.get("/incidence")
@jwt_required()
def incidence():
    """
    Taux d'incidence (cas pour 100 000 habitants).
    - Si ?annee=YYYY : incidence de l'année.
    - Sinon : incidence annuelle MOYENNE sur la période (cas / nb_années / pop × 100k).
    """
    annee = request.args.get("annee", type=int)

    cond, params = "", {}
    if annee:
        cond = "WHERE t.annee = :annee"
        params["annee"] = annee

    # Total des cas + nombre d'années couvertes (pour annualiser si "Toutes")
    glob = db.session.execute(text(f"""
        SELECT COUNT(f.id_cas) AS nb_cas, COUNT(DISTINCT t.annee) AS nb_annees
        FROM fait_cas_tb f
        JOIN dim_temps t ON f.id_temps = t.id_temps
        {cond}
    """), params).mappings().one()

    nb_cas    = int(glob["nb_cas"] or 0)
    nb_annees = int(glob["nb_annees"] or 1) or 1

    def _taux(cas, pop):
        """Cas annualisés pour 100 000 habitants (None si population inconnue)."""
        if not pop:
            return None
        cas_annuels = cas if annee else cas / nb_annees
        return round(cas_annuels / pop * 100000, 1)

    taux_global = _taux(nb_cas, POPULATION_TANGER_TOTAL)

    # Détail par commune
    rows = db.session.execute(text(f"""
        SELECT l.commune, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_lieu  l ON f.id_lieu  = l.id_lieu
        JOIN dim_temps t ON f.id_temps = t.id_temps
        {cond}
        GROUP BY l.commune
        ORDER BY nb_cas DESC
    """), params).mappings().all()

    communes = []
    for r in rows:
        nb  = int(r["nb_cas"])
        pop = POPULATION_COMMUNES.get(r["commune"])
        communes.append({
            "commune":    r["commune"],
            "nb_cas":     nb,
            "population": pop,
            "taux_100k":  _taux(nb, pop),
        })

    return jsonify({
        "annee":             annee,
        "nb_annees":         nb_annees,
        "cas_total":         nb_cas,
        "population_totale": POPULATION_TANGER_TOTAL,
        "taux_global_100k":  taux_global,
        "annualise":         annee is None,   # True = moyenne annuelle sur la période
        "communes":          communes,
        "source_population": SOURCE_POPULATION,
    }), 200
