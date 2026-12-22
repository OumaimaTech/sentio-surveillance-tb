"""
Script d'initialisation : crée la base de données et toutes les tables.
À exécuter une seule fois avant l'ETL.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()


def init_db():
    sql_path = os.path.join(os.path.dirname(__file__), "..", "database", "create_tables.sql")

    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL manquant dans .env")

    engine = create_engine(url)

    with open(sql_path, "r", encoding="utf-8") as f:
        sql = f.read()

    # Exécuter chaque instruction séparément
    instructions = [s.strip() for s in sql.split(";") if s.strip() and not s.strip().startswith("--")]

    with engine.connect() as conn:
        for instruction in instructions:
            if instruction:
                try:
                    conn.execute(text(instruction))
                except Exception as e:
                    print(f"  Avertissement: {e}")
        conn.commit()

    print("Base de données initialisée avec succès.")
    print("Tables créées: dim_patient, dim_temps, dim_lieu, dim_centre_sante,")
    print("               dim_maladie, dim_antecedents, fait_cas_tb, users")


if __name__ == "__main__":
    init_db()
