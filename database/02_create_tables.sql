-- ============================================================
-- SENTIO TB TANGER — Création des tables
-- À exécuter en tant que sentio_user dans la base sentio_tb
-- ============================================================

-- ============================================================
-- DIMENSION 1 : DIM_PATIENT
-- Qui est le patient ? (genre, âge)
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_patient (
    id_patient      SERIAL       PRIMARY KEY,
    genre           VARCHAR(10)  NOT NULL
                        CHECK (genre IN ('Masculin', 'Féminin')),
    date_naissance  DATE,
    age             INTEGER
                        CHECK (age >= 0 AND age <= 120),
    tranche_age     VARCHAR(20)
                        CHECK (tranche_age IN ('0-14', '15-24', '25-44', '45-64', '65+'))
);

COMMENT ON TABLE  dim_patient             IS 'Dimension patient : informations démographiques';
COMMENT ON COLUMN dim_patient.genre       IS 'Masculin ou Féminin';
COMMENT ON COLUMN dim_patient.tranche_age IS 'Tranche épidémiologique OMS : 0-14, 15-24, 25-44, 45-64, 65+';


-- ============================================================
-- DIMENSION 2 : DIM_TEMPS
-- Quand le cas a-t-il été diagnostiqué ?
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_temps (
    id_temps        SERIAL       PRIMARY KEY,
    date_diagnostic DATE         NOT NULL UNIQUE,
    annee           INTEGER      NOT NULL
                        CHECK (annee BETWEEN 2020 AND 2030),
    mois            INTEGER      NOT NULL
                        CHECK (mois BETWEEN 1 AND 12),
    nom_mois        VARCHAR(15)  NOT NULL,
    trimestre       INTEGER      NOT NULL
                        CHECK (trimestre BETWEEN 1 AND 4),
    semaine         INTEGER      NOT NULL
                        CHECK (semaine BETWEEN 1 AND 53),
    jour_semaine    VARCHAR(12)
);

COMMENT ON TABLE dim_temps IS 'Dimension temps : décomposition temporelle pour analyses épidémiologiques';


-- ============================================================
-- DIMENSION 3 : DIM_LIEU
-- Où habite le patient ? (commune de Tanger)
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_lieu (
    id_lieu         SERIAL        PRIMARY KEY,
    commune         VARCHAR(100)  NOT NULL UNIQUE,
    latitude        NUMERIC(10,6),
    longitude       NUMERIC(10,6),
    zone_urbaine    BOOLEAN
);

COMMENT ON TABLE  dim_lieu           IS 'Dimension lieu : communes de résidence dans le périmètre Tanger';
COMMENT ON COLUMN dim_lieu.latitude  IS 'Coordonnées GPS pour cartographie GeoPandas/Folium';
COMMENT ON COLUMN dim_lieu.longitude IS 'Coordonnées GPS pour cartographie GeoPandas/Folium';


-- ============================================================
-- DIMENSION 4 : DIM_CENTRE_SANTE
-- Dans quel centre le cas a-t-il été pris en charge ?
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_centre_sante (
    id_centre   SERIAL      PRIMARY KEY,
    nom_centre  VARCHAR(150) NOT NULL,
    type_centre VARCHAR(10)  NOT NULL
                    CHECK (type_centre IN ('CSU-1', 'CSU-2', 'CSR-1'))
);

COMMENT ON TABLE  dim_centre_sante             IS 'Centres de santé (rattachement du patient)';
COMMENT ON COLUMN dim_centre_sante.type_centre IS 'CSU-1 = Centre Santé Urbain niveau 1, CSU-2 = niveau 2, CSR-1 = Rural niveau 1';


-- ============================================================
-- DIMENSION 5 : DIM_MALADIE
-- Quelle forme de tuberculose ?
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_maladie (
    id_maladie              SERIAL       PRIMARY KEY,
    site_maladie            VARCHAR(60)  NOT NULL,
    type_tb_pulmonaire      VARCHAR(100),
    site_extra_pulmonaire   VARCHAR(100),
    tep_multifocale         VARCHAR(5)
                                CHECK (tep_multifocale IN ('Oui', 'Non', NULL))
);

COMMENT ON TABLE  dim_maladie                        IS 'Caractéristiques cliniques de la maladie TB';
COMMENT ON COLUMN dim_maladie.site_maladie           IS 'Pulmonaire / Extra-pulmonaire / Pulmonaire et extra-pulmonaire';
COMMENT ON COLUMN dim_maladie.tep_multifocale        IS 'TB Extra-Pulmonaire multifocale : Oui ou Non';


-- ============================================================
-- DIMENSION 6 : DIM_ANTECEDENTS
-- Le patient a-t-il déjà eu un traitement TB ?
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_antecedents (
    id_antecedent   SERIAL      PRIMARY KEY,
    type_antecedent VARCHAR(60) NOT NULL UNIQUE
);

COMMENT ON TABLE dim_antecedents IS 'Antécédents de traitement TB (classification OMS)';

-- Données fixes OMS (insérées une seule fois)
INSERT INTO dim_antecedents (type_antecedent) VALUES
    ('Nouveau'),
    ('Rechute'),
    ('Traitement après perte de vue'),
    ('Traitement après échec'),
    ('Inconnu')
ON CONFLICT (type_antecedent) DO NOTHING;


-- ============================================================
-- TABLE UTILISATEURS (authentification JWT)
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL       PRIMARY KEY,
    username      VARCHAR(80)  NOT NULL UNIQUE,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nom_complet   VARCHAR(120),
    role          VARCHAR(20)  NOT NULL DEFAULT 'docteur'
                      CHECK (role IN ('admin', 'docteur')),
    actif         BOOLEAN      NOT NULL DEFAULT TRUE,
    en_attente    BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE  users             IS 'Utilisateurs de la plateforme Sentio avec rôles JWT';
COMMENT ON COLUMN users.role        IS 'admin: administration complète | docteur: consultation des données';
COMMENT ON COLUMN users.nom_complet IS 'Nom complet affiché dans l''interface';
COMMENT ON COLUMN users.en_attente  IS 'TRUE = inscription en attente de validation par un administrateur';


-- ============================================================
-- TABLE DES FAITS : FAIT_CAS_TB  (cœur du schéma en étoile)
-- Chaque ligne = 1 cas de tuberculose diagnostiqué
-- ============================================================
CREATE TABLE IF NOT EXISTS fait_cas_tb (
    id_cas          SERIAL   PRIMARY KEY,
    id_patient      INTEGER  NOT NULL
                        REFERENCES dim_patient(id_patient),
    id_temps        INTEGER  NOT NULL
                        REFERENCES dim_temps(id_temps),
    id_lieu         INTEGER  NOT NULL
                        REFERENCES dim_lieu(id_lieu),
    id_centre       INTEGER  NOT NULL
                        REFERENCES dim_centre_sante(id_centre),
    id_maladie      INTEGER  NOT NULL
                        REFERENCES dim_maladie(id_maladie),
    id_antecedent   INTEGER  NOT NULL
                        REFERENCES dim_antecedents(id_antecedent),
    annee_source    INTEGER  NOT NULL
                        CHECK (annee_source IN (2023, 2024, 2025))
);

COMMENT ON TABLE fait_cas_tb IS 'Table des faits. Chaque ligne = 1 cas diagnostiqué.';


-- ============================================================
-- INDEX (accélèrent les requêtes analytiques et les jointures)
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_fait_id_temps    ON fait_cas_tb(id_temps);
CREATE INDEX IF NOT EXISTS idx_fait_id_lieu     ON fait_cas_tb(id_lieu);
CREATE INDEX IF NOT EXISTS idx_fait_id_centre   ON fait_cas_tb(id_centre);
CREATE INDEX IF NOT EXISTS idx_fait_id_maladie  ON fait_cas_tb(id_maladie);
CREATE INDEX IF NOT EXISTS idx_fait_annee       ON fait_cas_tb(annee_source);
CREATE INDEX IF NOT EXISTS idx_temps_annee_mois ON dim_temps(annee, mois);
CREATE INDEX IF NOT EXISTS idx_temps_date       ON dim_temps(date_diagnostic);
CREATE INDEX IF NOT EXISTS idx_lieu_commune     ON dim_lieu(commune);


-- ============================================================
-- Vérification finale : compter les tables créées
-- ============================================================
SELECT table_name
FROM   information_schema.tables
WHERE  table_schema = 'public'
ORDER  BY table_name;
