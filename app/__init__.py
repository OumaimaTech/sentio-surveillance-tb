from flask import Flask, jsonify, request
from flask_jwt_extended import JWTManager
from .models.database import db
from .config.config import config

jwt = JWTManager()


# ── Réponses JSON pour les erreurs JWT ────────────────────────────────────────
# Par défaut, flask-jwt-extended renvoie des messages techniques en anglais
# (ex. "Missing JWT in headers or cookies"). On les remplace par des messages
# clairs en français, au format {"error": ...} attendu par le frontend (api.js).

@jwt.unauthorized_loader
def _jwt_manquant(raison):
    return jsonify({"error": "Authentification requise, veuillez vous connecter"}), 401


@jwt.invalid_token_loader
def _jwt_invalide(raison):
    return jsonify({"error": "Session invalide, veuillez vous reconnecter"}), 401


@jwt.expired_token_loader
def _jwt_expire(entete, payload):
    return jsonify({"error": "Session expirée, veuillez vous reconnecter"}), 401


@jwt.needs_fresh_token_loader
def _jwt_fresh(entete, payload):
    return jsonify({"error": "Reconnexion requise pour cette action"}), 401


@jwt.revoked_token_loader
def _jwt_revoque(entete, payload):
    return jsonify({"error": "Session révoquée, veuillez vous reconnecter"}), 401


def create_app(env: str = "development") -> Flask:
    app = Flask(__name__)
    app.config.from_object(config[env])

    db.init_app(app)
    jwt.init_app(app)

    from .routes.auth         import auth_bp
    from .routes.stats        import stats_bp
    from .routes.anomalies    import anomalies_bp
    from .routes.predictions  import predictions_bp
    from .routes.map          import map_bp
    from .routes.views        import views_bp
    from .routes.qualite      import qualite_bp
    from .routes.rapports     import rapports_bp
    from .routes.admin_routes import admin_bp
    from .routes.landing      import landing_bp

    app.register_blueprint(views_bp)
    app.register_blueprint(auth_bp,        url_prefix="/auth")
    app.register_blueprint(stats_bp,       url_prefix="/api/stats")
    app.register_blueprint(anomalies_bp,   url_prefix="/api/anomalies")
    app.register_blueprint(predictions_bp, url_prefix="/api/predictions")
    app.register_blueprint(map_bp,         url_prefix="/api/map")
    app.register_blueprint(qualite_bp,     url_prefix="/api/qualite")
    app.register_blueprint(rapports_bp,    url_prefix="/api/rapports")
    app.register_blueprint(admin_bp,       url_prefix="/api/admin")
    app.register_blueprint(landing_bp,     url_prefix="/api/landing")

    @app.get("/health")
    def health():
        return jsonify({"app": "Sentio TB Tanger", "status": "running"}), 200

    _enregistrer_erreurs(app)

    with app.app_context():
        _init_db(app)
        _prechauffer_modeles(app)

    return app


def _enregistrer_erreurs(app):
    """
    Renvoie du JSON (et non la page HTML par défaut de Flask) pour les erreurs
    survenant sur une route d'API (/api/... ou /auth/...). Ainsi le frontend
    reçoit toujours du JSON exploitable, jamais un « <!doctype html> » cassant.
    Pour les pages normales, on garde la page HTML habituelle du navigateur.
    """
    def _est_api():
        return request.path.startswith("/api/") or request.path.startswith("/auth/")

    @app.errorhandler(404)
    def _err_404(e):
        if _est_api():
            return jsonify({"error": "Ressource introuvable"}), 404
        return e

    @app.errorhandler(405)
    def _err_405(e):
        if _est_api():
            return jsonify({"error": "Méthode non autorisée"}), 405
        return e

    @app.errorhandler(500)
    def _err_500(e):
        if _est_api():
            return jsonify({"error": "Une erreur interne est survenue, réessayez"}), 500
        return "Une erreur interne est survenue.", 500


def _prechauffer_modeles(app):
    """
    Entraîne les modèles une seule fois au démarrage et garde les résultats en
    cache mémoire. Les pages Prévision / Mois inhabituels affichent ensuite
    directement ces résultats, sans réentraîner à chaque consultation.

    Protégé par try/except : si la base n'est pas prête, l'application démarre
    quand même et les modèles seront calculés à la première requête.
    """
    try:
        from .services.ml_services import prechauffer_modeles
        print("[sentio] Entraînement des modèles au démarrage…")
        prechauffer_modeles(db.engine)
        print("[sentio] Modèles prêts (cache rempli).")
    except Exception as e:
        print(f"[sentio] Préchauffage des modèles ignoré : {e}")


def _init_db(app):
    """
    Crée les tables existantes (déjà autorisées) et ignore silencieusement
    les nouvelles tables si les droits PostgreSQL sont insuffisants.
    Lancer database/03_nouvelles_tables_uml.sql en superuser pour les créer.
    """
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import ProgrammingError, OperationalError

    # Tables qui existent déjà en DB → pas de CREATE nécessaire
    TABLES_EXISTANTES = {
        "dim_patient", "dim_temps", "dim_lieu", "dim_centre_sante",
        "dim_maladie", "dim_antecedents", "fait_cas_tb", "users",
    }

    try:
        inspector = inspect(db.engine)
        tables_en_db = set(inspector.get_table_names())
    except Exception:
        tables_en_db = set()

    # Créer uniquement les tables qui n'existent pas encore
    # et pour lesquelles on a les droits
    from .models.database import db as _db
    meta = _db.metadata

    for nom_table, table_obj in meta.tables.items():
        if nom_table in tables_en_db:
            continue  # déjà créée → skip
        try:
            table_obj.create(bind=db.engine, checkfirst=True)
            print(f"[sentio] Table '{nom_table}' créée.")
        except (ProgrammingError, OperationalError) as e:
            if "InsufficientPrivilege" in str(e) or "permission denied" in str(e).lower():
                print(
                    f"[sentio] Table '{nom_table}' : droits insuffisants. "
                    "Lancer database/03_nouvelles_tables_uml.sql en superuser."
                )
            else:
                print(f"[sentio] Table '{nom_table}' : {e}")
        except Exception as e:
            print(f"[sentio] Table '{nom_table}' ignorée : {e}")
