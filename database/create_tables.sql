-- ============================================================
-- Sentio TB Tanger — Schéma en étoile PostgreSQL
-- NB : script historique. Le script de référence maintenu est
--    database/02_create_tables.sql (exécuter celui-ci en priorité).
-- ============================================================

-- Créer la base de données (à exécuter une seule fois en dehors)
-- CREATE DATABASE sentio_tb;

-- ============================================================
-- 1. TABLE DE DIMENSION : DIM_PATIENT
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_patient (
    id_patient      SERIAL PRIMARY KEY,
    genre           VARCHAR(10)  NOT NULL CHECK (genre IN ('Masculin', 'Féminin')),
    date_naissance  DATE,
    age             INTEGER      CHECK (age >= 0 AND age <= 120),
    tranche_age     VARCHAR(20)             -- '0-14', '15-24', '25-44', '45-64', '65+'
);

-- ============================================================
-- 2. TABLE DE DIMENSION : DIM_TEMPS
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_temps (
    id_temps        SERIAL PRIMARY KEY,
    date_diagnostic DATE         NOT NULL UNIQUE,
    annee           INTEGER      NOT NULL,
    mois            INTEGER      NOT NULL CHECK (mois BETWEEN 1 AND 12),
    nom_mois        VARCHAR(15)  NOT NULL,
    trimestre       INTEGER      NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    semaine         INTEGER      NOT NULL CHECK (semaine BETWEEN 1 AND 53),
    jour_semaine    VARCHAR(12)
);

-- ============================================================
-- 3. TABLE DE DIMENSION : DIM_LIEU
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_lieu (
    id_lieu         SERIAL PRIMARY KEY,
    commune         VARCHAR(100) NOT NULL UNIQUE,
    latitude        NUMERIC(10, 6),
    longitude       NUMERIC(10, 6),
    zone_urbaine    BOOLEAN
);

-- ============================================================
-- 4. TABLE DE DIMENSION : DIM_CENTRE_SANTE
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_centre_sante (
    id_centre       SERIAL PRIMARY KEY,
    nom_centre      VARCHAR(150) NOT NULL,
    type_centre     VARCHAR(10)  NOT NULL CHECK (type_centre IN ('CSU-1', 'CSU-2', 'CSR-1'))
);

-- ============================================================
-- 5. TABLE DE DIMENSION : DIM_MALADIE
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_maladie (
    id_maladie              SERIAL PRIMARY KEY,
    site_maladie            VARCHAR(50)  NOT NULL,   -- Pulmonaire / Extra-pulmonaire / Pulmonaire et extra-pulmonaire
    type_tb_pulmonaire      VARCHAR(100),
    site_extra_pulmonaire   VARCHAR(100),
    tep_multifocale         VARCHAR(10)              -- Oui / Non
);

-- ============================================================
-- 6. TABLE DE DIMENSION : DIM_ANTECEDENTS
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_antecedents (
    id_antecedent   SERIAL PRIMARY KEY,
    type_antecedent VARCHAR(60) NOT NULL UNIQUE
    -- Nouveau / Rechute / Traitement après perte de vue / Traitement après échec / Inconnu
);

-- ============================================================
-- 7. TABLE DES UTILISATEURS (Auth JWT)
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(80)  NOT NULL UNIQUE,
    email           VARCHAR(120) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    nom_complet     VARCHAR(120),
    role            VARCHAR(20)  NOT NULL DEFAULT 'analyste'
                        CHECK (role IN ('admin', 'epidemiologue', 'analyste', 'decideur')),
    actif           BOOLEAN      NOT NULL DEFAULT TRUE,
    en_attente      BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================
-- 8. TABLE DES FAITS : FAIT_CAS_TB
-- ============================================================
CREATE TABLE IF NOT EXISTS fait_cas_tb (
    id_cas          SERIAL PRIMARY KEY,
    id_patient      INTEGER NOT NULL REFERENCES dim_patient(id_patient),
    id_temps        INTEGER NOT NULL REFERENCES dim_temps(id_temps),
    id_lieu         INTEGER NOT NULL REFERENCES dim_lieu(id_lieu),
    id_centre       INTEGER NOT NULL REFERENCES dim_centre_sante(id_centre),
    id_maladie      INTEGER NOT NULL REFERENCES dim_maladie(id_maladie),
    id_antecedent   INTEGER NOT NULL REFERENCES dim_antecedents(id_antecedent),
    annee_source    INTEGER NOT NULL CHECK (annee_source IN (2023, 2024, 2025))
);

-- ============================================================
-- INDEX pour optimiser les requêtes analytiques
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_fait_id_temps     ON fait_cas_tb(id_temps);
CREATE INDEX IF NOT EXISTS idx_fait_id_lieu      ON fait_cas_tb(id_lieu);
CREATE INDEX IF NOT EXISTS idx_fait_id_centre    ON fait_cas_tb(id_centre);
CREATE INDEX IF NOT EXISTS idx_fait_id_maladie   ON fait_cas_tb(id_maladie);
CREATE INDEX IF NOT EXISTS idx_fait_annee        ON fait_cas_tb(annee_source);
CREATE INDEX IF NOT EXISTS idx_temps_annee_mois  ON dim_temps(annee, mois);
CREATE INDEX IF NOT EXISTS idx_temps_date        ON dim_temps(date_diagnostic);

-- ============================================================
-- Données initiales : DIM_ANTECEDENTS
-- ============================================================
INSERT INTO dim_antecedents (type_antecedent) VALUES
    ('Nouveau'),
    ('Rechute'),
    ('Traitement après perte de vue'),
    ('Traitement après échec'),
    ('Inconnu')
ON CONFLICT (type_antecedent) DO NOTHING;
