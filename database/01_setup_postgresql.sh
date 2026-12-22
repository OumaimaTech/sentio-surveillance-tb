#!/bin/bash
# Les mots de passe viennent du fichier .env (voir .env.example).
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v app_password="$APP_DB_PASSWORD" -v readonly_password="$READONLY_DB_PASSWORD" <<'SQL'
-- ============================================================
-- SENTIO TB Tanger — Utilisateurs et permissions
-- Exécuté automatiquement par Docker au premier démarrage
-- ============================================================

-- Utilisateur application
CREATE USER sentio_user WITH
    PASSWORD    :'app_password'
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    LOGIN;

-- Utilisateur lecture seule
CREATE USER sentio_readonly WITH
    PASSWORD    :'readonly_password'
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    LOGIN;

-- Droits sur la base sentio_tb
GRANT ALL PRIVILEGES ON DATABASE sentio_tb TO sentio_user;

-- Droits sur le schéma public
GRANT USAGE ON SCHEMA public TO sentio_user;
GRANT USAGE ON SCHEMA public TO sentio_readonly;

-- Droits sur les futures tables
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sentio_user;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO sentio_user;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT ON TABLES TO sentio_readonly;
SQL
