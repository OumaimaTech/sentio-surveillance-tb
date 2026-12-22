-- ═══════════════════════════════════════════════════════════════════════════
-- Migration : Nouvelles tables conformes à l'ERD UML Sentio
-- À exécuter en tant que superuser PostgreSQL (postgres) :
--   psql -U postgres -d sentio_tb -f 03_nouvelles_tables_uml.sql
-- ═══════════════════════════════════════════════════════════════════════════

-- 0. Permissions (PostgreSQL 15+)
GRANT ALL ON SCHEMA public TO sentio_user;

-- ─── 1. Colonne last_login dans users ──────────────────────────────────────
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS last_login TIMESTAMP WITHOUT TIME ZONE;

-- ─── 2. Table refresh_token (ERD + diagramme séquence JWT) ─────────────────
CREATE TABLE IF NOT EXISTS refresh_token (
    id              SERIAL      PRIMARY KEY,
    utilisateur_id  INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      VARCHAR(512) NOT NULL UNIQUE,
    expires_at      TIMESTAMP   NOT NULL,
    revoked         BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_rt_utilisateur ON refresh_token(utilisateur_id);
CREATE INDEX IF NOT EXISTS idx_rt_token_hash  ON refresh_token(token_hash);

-- ─── 3. Table anomalie (ERD + diagramme séquence anomalie) ─────────────────
CREATE TABLE IF NOT EXISTS anomalie (
    id                 SERIAL       PRIMARY KEY,
    methode            VARCHAR(50)  NOT NULL,           -- isolation-forest / zscore / cusum
    annee              INTEGER,                          -- filtre année (NULL = toutes)
    site_maladie       VARCHAR(60),                      -- filtre type TB (NULL = tous)
    mois_anomalie      VARCHAR(7)   NOT NULL,            -- YYYY-MM
    nb_cas             INTEGER,
    score              FLOAT,                            -- score du détecteur
    niveau_criticite   VARCHAR(10)  NOT NULL DEFAULT 'vert',  -- rouge / orange / vert
    contamination      FLOAT,                            -- paramètre IF
    seuil_z            FLOAT,                            -- paramètre Z-score
    cusum_k            FLOAT,                            -- paramètre CUSUM
    cusum_h            FLOAT,                            -- paramètre CUSUM
    traitee            BOOLEAN      NOT NULL DEFAULT FALSE,
    detectee_at        TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_anomalie_mois     ON anomalie(mois_anomalie);
CREATE INDEX IF NOT EXISTS idx_anomalie_criticite ON anomalie(niveau_criticite);
CREATE INDEX IF NOT EXISTS idx_anomalie_methode  ON anomalie(methode);

-- ─── 4. Table prediction (ERD) ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS prediction (
    id                 SERIAL       PRIMARY KEY,
    modele_utilise     VARCHAR(50)  NOT NULL,    -- prophet / sarima / xgboost
    annees_train       VARCHAR(20),              -- ex: "2023,2024,2025"
    site_maladie       VARCHAR(60),
    horizon_mois       INTEGER      NOT NULL,    -- 3 / 6 / 12
    rmse               FLOAT,
    mae                FLOAT,
    mape               FLOAT,
    r2                 FLOAT,
    aic                FLOAT,
    premiere_prevision FLOAT,
    mois_pic_prevu     VARCHAR(7),               -- YYYY-MM
    valeur_pic_prevue  INTEGER,
    genere_at          TIMESTAMP    NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pred_modele ON prediction(modele_utilise);
CREATE INDEX IF NOT EXISTS idx_pred_date   ON prediction(genere_at);

-- ─── Droits pour sentio_user ────────────────────────────────────────────────
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE refresh_token TO sentio_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE anomalie       TO sentio_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE prediction     TO sentio_user;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sentio_user;

SELECT 'Migration 03 terminee avec succes' AS statut;
