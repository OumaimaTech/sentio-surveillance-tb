from flask import Blueprint, render_template

views_bp = Blueprint("views", __name__)


@views_bp.get("/")
def index():
    return render_template("landing.html")


@views_bp.get("/login")
def login():
    return render_template("login.html")


@views_bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html", page="dashboard")


@views_bp.get("/anomalies")
def anomalies():
    return render_template("anomalies.html", page="anomalies")


@views_bp.get("/predictions")
def predictions():
    return render_template("predictions.html", page="predictions")


@views_bp.get("/map")
def map_view():
    return render_template("map.html", page="map")


@views_bp.get("/qualite")
def qualite():
    return render_template("qualite.html", page="qualite")


@views_bp.get("/rapports")
def rapports():
    return render_template("rapports.html", page="rapports")


@views_bp.get("/admin")
def admin():
    # La protection de rôle est gérée côté client (guardAdmin() dans admin.html)
    # Les API /api/admin/* sont elles protégées par @jwt_required() + require_admin()
    return render_template("admin.html", page="admin")
