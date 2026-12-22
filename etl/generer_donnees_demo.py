"""
Génère un fichier Excel de données FICTIVES pour essayer l'application.

Toutes les valeurs sont tirées au hasard. Elles ne reproduisent aucune donnée
réelle et ne doivent pas servir à une analyse épidémiologique.

Usage :
    python etl/generer_donnees_demo.py [nombre_de_lignes]
"""

import os
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

from referentiel_centres import CENTRES

SORTIE = os.path.join(os.path.dirname(__file__), "..", "data", "donnees_tb.xlsx")
DEBUT, FIN = date(2023, 1, 1), date(2025, 12, 31)

ANTECEDENTS = [
    "Nouveau", "Rechute", "Traitement après perte de vue",
    "Traitement après échec", "Inconnu",
]


def generer(n: int, graine: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(graine)
    lignes = []
    for _ in range(n):
        diagnostic = DEBUT + timedelta(days=int(rng.integers(0, (FIN - DEBUT).days + 1)))
        naissance = diagnostic - timedelta(days=int(rng.integers(365, 90 * 365)))
        site = str(rng.choice(["Pulmonaire", "Extra-pulmonaire"]))
        pulmonaire = site == "Pulmonaire"
        lignes.append({
            "Date de diagnostic": pd.Timestamp(diagnostic),
            "Année de diagnostic": diagnostic.year,
            "Sexe": str(rng.choice(["Masculin", "Féminin"])),
            "Date de naissance": pd.Timestamp(naissance),
            "Âge (années)": (diagnostic - naissance).days // 365,
            "Centre de santé de rattachement": str(rng.choice(list(CENTRES))),
            "Site de la maladie": site,
            "Type de TB pulmonaire": (
                str(rng.choice(["Confirmée bactériologiquement", "Diagnostiquée cliniquement"]))
                if pulmonaire else None
            ),
            "Site extra-pulmonaire": (
                None if pulmonaire else str(rng.choice(["Pleurale", "Ganglionnaire", "Autre"]))
            ),
            "TEP multifocale": None if pulmonaire else str(rng.choice(["Oui", "Non"])),
            "Antécédent de traitement": str(rng.choice(ANTECEDENTS)),
        })
    return pd.DataFrame(lignes)


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    if os.path.exists(SORTIE):
        sys.exit(f"Le fichier existe déjà, rien n'a été modifié : {os.path.normpath(SORTIE)}")
    os.makedirs(os.path.dirname(SORTIE), exist_ok=True)
    generer(n).to_excel(SORTIE, index=False)
    print(f"{n} lignes fictives écrites dans {os.path.normpath(SORTIE)}")
