import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


def _database_url() -> str:
    """URL de connexion PostgreSQL, normalisée pour les hébergeurs cloud."""
    url = os.getenv("DATABASE_URL")
    if not url:
        url = (
            f"postgresql://{os.getenv('DB_USER', 'postgres')}:"
            f"{os.getenv('DB_PASSWORD', '')}@"
            f"{os.getenv('DB_HOST', 'localhost')}:"
            f"{os.getenv('DB_PORT', '5432')}/"
            f"{os.getenv('DB_NAME', 'sentio_tb')}"
        )
    # Certains hébergeurs (Heroku, anciens Render) fournissent postgres:// → SQLAlchemy exige postgresql://
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_NAME = os.getenv("DB_NAME", "sentio_tb")
    DB_USER = os.getenv("DB_USER", "postgres")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DATABASE_URL = _database_url()

    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-key")
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB max upload

    # ── JWT : tokens lus dans l'en-tête (appels API) ET les cookies ──
    # NB : la protection des pages (ex : /dashboard) est assurée CÔTÉ CLIENT
    # (le JavaScript redirige vers /login si aucun token valide). Les données
    # sensibles restent protégées côté serveur au niveau des API (@jwt_required).
    JWT_TOKEN_LOCATION = ["headers", "cookies"]
    JWT_COOKIE_SAMESITE = "Lax"          # protège contre le CSRF inter-site
    JWT_COOKIE_CSRF_PROTECT = False      # l'API est déjà protégée par l'en-tête Authorization ; pages en GET seul
    JWT_COOKIE_SECURE = False            # NB : passer à True en production (HTTPS obligatoire)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)    # une journée de travail
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = False   # True pour déboguer le SQL (très verbeux)


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_ECHO = False
    JWT_COOKIE_SECURE = True   # cookies envoyés uniquement en HTTPS (fourni par l'hébergeur)
    # Reconnexion auto si la base cloud ferme les connexions inactives
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 300}


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
