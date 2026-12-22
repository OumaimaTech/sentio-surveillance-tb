import os
import sys
import logging
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import text
from ..models.database import db
import math

map_bp = Blueprint("map", __name__)
log = logging.getLogger(__name__)

# CDTMR Tanger — référence pour les distances
CDTMR_LAT = 35.7759
CDTMR_LON = -5.8099

# ── Coordonnées GPS des centres de santé (etl/referentiel_centres.py) ──
# Les centres n'ont pas de coordonnées en base : on les lit dans le référentiel.
_etl_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "etl"))
if _etl_dir not in sys.path:
    sys.path.insert(0, _etl_dir)
from referentiel_centres import COORDS_CENTRES  # noqa: E402

_unmatched = set()


def resolve_coord(nom):
    """Coordonnée (lat, lon) du centre, ou None s'il est absent du référentiel."""
    coord = COORDS_CENTRES.get(nom)
    if coord is None and nom != "Centre non spécifié" and nom not in _unmatched:
        _unmatched.add(nom)
        log.warning("Centre sans coordonnées (ignoré sur la carte) : %r", nom)
    return coord


def haversine(lat1, lon1, lat2, lon2):
    """Distance en km entre deux points GPS."""
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return round(R * 2 * math.asin(math.sqrt(a)), 2)


# ── Données carte principale (cluster par commune) ────────────────────────────
@map_bp.get("/communes")
@jwt_required()
def communes():
    annee = request.args.get("annee", type=int)
    where  = "AND t.annee = :annee" if annee else ""
    params = {"annee": annee} if annee else {}

    rows = db.session.execute(text(f"""
        SELECT
            l.commune,
            l.latitude,
            l.longitude,
            l.zone_urbaine,
            COUNT(f.id_cas)                                         AS nb_cas,
            COUNT(CASE WHEN m.site_maladie ILIKE '%Pulmonaire%' AND m.site_maladie NOT ILIKE '%extra%' THEN 1 END) AS nb_pulmonaire,
            COUNT(CASE WHEN m.site_maladie ILIKE '%Extra%'                                            THEN 1 END) AS nb_extra_pulmonaire,
            COUNT(CASE WHEN m.site_maladie ILIKE '%et extra%'                                         THEN 1 END) AS nb_mixte
        FROM fait_cas_tb f
        JOIN dim_lieu    l ON f.id_lieu    = l.id_lieu
        JOIN dim_maladie m ON f.id_maladie = m.id_maladie
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        WHERE l.latitude IS NOT NULL {where}
        GROUP BY l.commune, l.latitude, l.longitude, l.zone_urbaine
        ORDER BY nb_cas DESC
    """), params).mappings().all()

    result = []
    for r in rows:
        lat, lon = float(r["latitude"]), float(r["longitude"])
        dist = haversine(lat, lon, CDTMR_LAT, CDTMR_LON)

        nb   = int(r["nb_cas"])
        pulm = int(r["nb_pulmonaire"] or 0)
        xtra = int(r["nb_extra_pulmonaire"] or 0)
        mixte= int(r["nb_mixte"] or 0)

        # Type dominant
        dominant = "Pulmonaire"
        if xtra > pulm and xtra > mixte:   dominant = "Extra-pulmonaire"
        elif mixte > pulm and mixte > xtra: dominant = "Mixte"

        result.append({
            "commune":           r["commune"],
            "latitude":          lat,
            "longitude":         lon,
            "zone_urbaine":      r["zone_urbaine"],
            "nb_cas":            nb,
            "nb_pulmonaire":     pulm,
            "nb_extra_pulmonaire": xtra,
            "nb_mixte":          mixte,
            "type_dominant":     dominant,
            "distance_cdtmr_km": dist,
        })

    return jsonify(result), 200


# ── Heatmap hebdomadaire ──────────────────────────────────────────────────────
@map_bp.get("/heatmap")
@jwt_required()
def heatmap():
    rows = db.session.execute(text("""
        SELECT l.commune, l.latitude, l.longitude,
               t.annee, t.semaine, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_lieu  l ON f.id_lieu  = l.id_lieu
        JOIN dim_temps t ON f.id_temps = t.id_temps
        WHERE l.latitude IS NOT NULL
        GROUP BY l.commune, l.latitude, l.longitude, t.annee, t.semaine
        ORDER BY t.annee, t.semaine
    """)).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Centres de santé ──────────────────────────────────────────────────────────
@map_bp.get("/centres")
@jwt_required()
def centres():
    rows = db.session.execute(text("""
        SELECT c.nom_centre, c.type_centre, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_centre_sante c ON f.id_centre = c.id_centre
        GROUP BY c.nom_centre, c.type_centre
        ORDER BY nb_cas DESC
    """)).mappings().all()
    return jsonify([dict(r) for r in rows]), 200


# ── Centres de santé géolocalisés (coords + répartition TB + distance CDTMR) ──
@map_bp.get("/centres-geo")
@jwt_required()
def centres_geo():
    annee  = request.args.get("annee", type=int)
    where  = "AND t.annee = :annee" if annee else ""
    params = {"annee": annee} if annee else {}

    rows = db.session.execute(text(f"""
        SELECT
            c.nom_centre,
            c.type_centre,
            COUNT(f.id_cas)                                                                                AS nb_cas,
            COUNT(CASE WHEN m.site_maladie ILIKE '%Pulmonaire%' AND m.site_maladie NOT ILIKE '%extra%' THEN 1 END) AS nb_pulmonaire,
            COUNT(CASE WHEN m.site_maladie ILIKE '%Extra%'                                            THEN 1 END) AS nb_extra_pulmonaire,
            COUNT(CASE WHEN m.site_maladie ILIKE '%et extra%'                                         THEN 1 END) AS nb_mixte
        FROM fait_cas_tb f
        JOIN dim_centre_sante c ON f.id_centre   = c.id_centre
        JOIN dim_maladie      m ON f.id_maladie  = m.id_maladie
        JOIN dim_temps        t ON f.id_temps    = t.id_temps
        WHERE 1=1 {where}
        GROUP BY c.nom_centre, c.type_centre
        ORDER BY nb_cas DESC
    """), params).mappings().all()

    result = []
    for r in rows:
        coord = resolve_coord(r["nom_centre"])
        if not coord:
            continue   # centre sans coordonnées connues → ignoré sur la carte
        lat, lon = float(coord[0]), float(coord[1])
        result.append({
            "nom_centre":          r["nom_centre"],
            "type_centre":         r["type_centre"],
            "latitude":            lat,
            "longitude":           lon,
            "nb_cas":              int(r["nb_cas"]),
            "nb_pulmonaire":       int(r["nb_pulmonaire"] or 0),
            "nb_extra_pulmonaire": int(r["nb_extra_pulmonaire"] or 0),
            "nb_mixte":            int(r["nb_mixte"] or 0),
            "distance_cdtmr_km":   haversine(lat, lon, CDTMR_LAT, CDTMR_LON),
        })

    return jsonify(result), 200


def _centres_records(annee):
    """Renvoie la liste des centres géolocalisés (coords + TB + distance)."""
    where  = "AND t.annee = :annee" if annee else ""
    params = {"annee": annee} if annee else {}
    rows = db.session.execute(text(f"""
        SELECT c.nom_centre, c.type_centre,
               COUNT(f.id_cas)                                                                                AS nb_cas,
               COUNT(CASE WHEN m.site_maladie ILIKE '%Pulmonaire%' AND m.site_maladie NOT ILIKE '%extra%' THEN 1 END) AS nb_pulmonaire,
               COUNT(CASE WHEN m.site_maladie ILIKE '%Extra%'                                            THEN 1 END) AS nb_extra_pulmonaire,
               COUNT(CASE WHEN m.site_maladie ILIKE '%et extra%'                                         THEN 1 END) AS nb_mixte
        FROM fait_cas_tb f
        JOIN dim_centre_sante c ON f.id_centre   = c.id_centre
        JOIN dim_maladie      m ON f.id_maladie  = m.id_maladie
        JOIN dim_temps        t ON f.id_temps    = t.id_temps
        WHERE 1=1 {where}
        GROUP BY c.nom_centre, c.type_centre
        ORDER BY nb_cas DESC
    """), params).mappings().all()
    out = []
    for r in rows:
        coord = resolve_coord(r["nom_centre"])
        if not coord:
            continue
        lat, lon = float(coord[0]), float(coord[1])
        out.append({
            "nom_centre":  r["nom_centre"],
            "type_centre": r["type_centre"],
            "nb_cas":      int(r["nb_cas"]),
            "nb_pulm":     int(r["nb_pulmonaire"] or 0),
            "nb_extra":    max(0, int(r["nb_extra_pulmonaire"] or 0) - int(r["nb_mixte"] or 0)),
            "nb_mixte":    int(r["nb_mixte"] or 0),
            "dist":        haversine(lat, lon, CDTMR_LAT, CDTMR_LON),
        })
    return out


# ── Export PDF du détail par centre de santé ─────────────────────────────────
@map_bp.get("/centres/export/pdf")
@jwt_required()
def export_centres_pdf():
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from flask import send_file
        import io

        annee   = request.args.get("annee", type=int)
        records = _centres_records(annee)
        total_cas = sum(r["nb_cas"] for r in records)

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                                rightMargin=1*cm, leftMargin=1*cm,
                                topMargin=1.5*cm, bottomMargin=1*cm)
        styles = getSampleStyleSheet()
        NAVY = colors.HexColor("#1A3C6E")
        TEAL = colors.HexColor("#329D9C")
        LITE = colors.HexColor("#EEF8F2")

        elems = []
        elems.append(Paragraph(
            "SENTIO — Détail par centre de santé (TB Tanger)",
            ParagraphStyle("t", parent=styles["Heading1"], textColor=NAVY, fontSize=14, leading=18, spaceAfter=4)))
        elems.append(Paragraph(
            f"Filtre : {('Année ' + str(annee)) if annee else 'Toutes les années (2023-2025)'}",
            ParagraphStyle("f", parent=styles["Normal"], textColor=TEAL, fontSize=9, spaceAfter=4)))
        elems.append(Paragraph(
            f"{len(records)} centres géolocalisés · {total_cas} cas",
            ParagraphStyle("i", parent=styles["Normal"], textColor=colors.HexColor("#4A6070"), fontSize=9, spaceAfter=10)))

        head = ["#", "Centre de santé", "Type", "Total cas", "Pulmonaire",
                "Extra-pulm.", "Pulm.+extra", "Dist. CDTMR (km)"]
        data = [head]
        for i, r in enumerate(records, 1):
            nom = r["nom_centre"] if len(r["nom_centre"]) <= 32 else r["nom_centre"][:30] + "…"
            data.append([str(i), nom, r["type_centre"], str(r["nb_cas"]),
                         str(r["nb_pulm"]), str(r["nb_extra"]), str(r["nb_mixte"]),
                         str(r["dist"])])

        col_widths = [1*cm, 8*cm, 2.2*cm, 2.4*cm, 2.6*cm, 2.6*cm, 2.6*cm, 3*cm]
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR",     (0, 0), (-1, 0), colors.white),
            ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",      (0, 0), (-1, 0), 8.5),
            ("ALIGN",         (0, 0), (-1, 0), "CENTER"),
            ("FONTSIZE",      (0, 1), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LITE]),
            ("GRID",          (0, 0), (-1, -1), 0.4, colors.HexColor("#D0E8E4")),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN",         (3, 1), (-1, -1), "CENTER"),
            ("TOPPADDING",    (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elems.append(t)

        doc.build(elems)
        buf.seek(0)
        filename = f"detail_centres_TB{('_' + str(annee)) if annee else ''}.pdf"
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=True, download_name=filename)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Stats carte résumé ────────────────────────────────────────────────────────
@map_bp.get("/stats")
@jwt_required()
def map_stats():
    annee  = request.args.get("annee", type=int)
    where  = "WHERE t.annee = :annee" if annee else ""
    params = {"annee": annee} if annee else {}

    r = db.session.execute(text(f"""
        SELECT
            COUNT(DISTINCT l.commune)  AS nb_communes,
            COUNT(f.id_cas)            AS total_cas,
            COUNT(CASE WHEN m.site_maladie ILIKE '%Pulmonaire%' AND m.site_maladie NOT ILIKE '%extra%' THEN 1 END) AS nb_pulmonaire,
            COUNT(CASE WHEN m.site_maladie ILIKE '%Extra%' THEN 1 END)    AS nb_extra,
            COUNT(CASE WHEN m.site_maladie ILIKE '%et extra%' THEN 1 END) AS nb_mixte
        FROM fait_cas_tb f
        JOIN dim_lieu    l ON f.id_lieu    = l.id_lieu
        JOIN dim_maladie m ON f.id_maladie = m.id_maladie
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        {where}
    """), params).mappings().one()

    return jsonify(dict(r)), 200
