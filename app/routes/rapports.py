from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import text
from ..models.database import db
from datetime import date, timedelta

rapports_bp = Blueprint("rapports", __name__)


def _get_derniere_date(db):
    """Retourne la dernière date de diagnostic dans la base."""
    r = db.session.execute(text("SELECT MAX(date_diagnostic) FROM dim_temps")).scalar()
    return r if r else date.today()

def _get_periode(type_rapport, date_debut=None, date_fin=None, db_ref=None):
    # Utiliser la dernière date réelle dans la base (pas today)
    if db_ref:
        fin_max = _get_derniere_date(db_ref)
    else:
        fin_max = date(2025, 12, 31)

    if type_rapport == "hebdomadaire":
        lundi = fin_max - timedelta(days=fin_max.weekday())
        return str(lundi), str(fin_max)
    elif type_rapport == "mensuel":
        debut = fin_max.replace(day=1)
        return str(debut), str(fin_max)
    elif date_debut and date_fin:
        return date_debut, date_fin
    # Par défaut : 30 derniers jours dans les données réelles
    return str(fin_max - timedelta(days=30)), str(fin_max)


def _rapport_data(date_debut, date_fin):
    rows_total = db.session.execute(text("""
        SELECT COUNT(f.id_cas) AS total,
               COUNT(CASE WHEN p.genre='Masculin' THEN 1 END) AS masculin,
               COUNT(CASE WHEN p.genre='Féminin'  THEN 1 END) AS feminin
        FROM fait_cas_tb f
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        JOIN dim_patient p ON f.id_patient = p.id_patient
        WHERE t.date_diagnostic BETWEEN :deb AND :fin
    """), {"deb": date_debut, "fin": date_fin}).mappings().one()

    rows_commune = db.session.execute(text("""
        SELECT l.commune, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps t ON f.id_temps = t.id_temps
        JOIN dim_lieu  l ON f.id_lieu  = l.id_lieu
        WHERE t.date_diagnostic BETWEEN :deb AND :fin
        GROUP BY l.commune ORDER BY nb_cas DESC LIMIT 10
    """), {"deb": date_debut, "fin": date_fin}).mappings().all()

    rows_maladie = db.session.execute(text("""
        SELECT m.site_maladie, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        JOIN dim_maladie m ON f.id_maladie = m.id_maladie
        WHERE t.date_diagnostic BETWEEN :deb AND :fin
        GROUP BY m.site_maladie ORDER BY nb_cas DESC
    """), {"deb": date_debut, "fin": date_fin}).mappings().all()

    rows_centre = db.session.execute(text("""
        SELECT c.nom_centre, c.type_centre, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps        t ON f.id_temps  = t.id_temps
        JOIN dim_centre_sante c ON f.id_centre = c.id_centre
        WHERE t.date_diagnostic BETWEEN :deb AND :fin
        GROUP BY c.nom_centre, c.type_centre ORDER BY nb_cas DESC LIMIT 10
    """), {"deb": date_debut, "fin": date_fin}).mappings().all()

    return {
        "periode":   {"debut": date_debut, "fin": date_fin},
        "resume":    dict(rows_total),
        "communes":  [dict(r) for r in rows_commune],
        "maladies":  [dict(r) for r in rows_maladie],
        "centres":   [dict(r) for r in rows_centre],
    }


# ── Données du rapport ────────────────────────────────────────────────────────
@rapports_bp.get("/data")
@jwt_required()
def rapport_data():
    type_r     = request.args.get("type", "hebdomadaire")
    date_debut = request.args.get("date_debut", "")
    date_fin   = request.args.get("date_fin",   "")
    deb, fin   = _get_periode(type_r, date_debut or None, date_fin or None, db)
    return jsonify(_rapport_data(deb, fin)), 200


# ── Export Excel ──────────────────────────────────────────────────────────────
@rapports_bp.get("/export/excel")
@jwt_required()
def export_excel():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        from openpyxl.chart import PieChart, BarChart, Reference
        from flask import send_file
        import io

        type_r     = request.args.get("type", "hebdomadaire")
        date_debut = request.args.get("date_debut", "")
        date_fin   = request.args.get("date_fin",   "")
        deb, fin   = _get_periode(type_r, date_debut or None, date_fin or None, db)
        data       = _rapport_data(deb, fin)

        wb = openpyxl.Workbook()
        ws_data  = wb.active
        ws_data.title = "Données"
        ws_chart = wb.create_sheet("Rapport TB")

        NAVY = "1A3C6E"
        TEAL = "329D9C"
        LITE = "EEF8F2"

        def header_cell(cell, txt, color, size=13):
            cell.value     = txt
            cell.font      = Font(bold=True, size=size, color="FFFFFF")
            cell.fill      = PatternFill("solid", fgColor=color)
            cell.alignment = Alignment(horizontal="center", vertical="center")

        def section_title(ws, txt, color):
            ws.append([txt])
            r = ws.max_row
            c = ws.cell(row=r, column=1)
            c.font      = Font(bold=True, size=11, color="FFFFFF")
            c.fill      = PatternFill("solid", fgColor=color)
            c.alignment = Alignment(vertical="center")
            ws.row_dimensions[r].height = 18

        def col_header(ws, cols, color):
            ws.append(cols)
            r = ws.max_row
            for ci, _ in enumerate(cols, 1):
                c = ws.cell(row=r, column=ci)
                c.font      = Font(bold=True, size=10, color="FFFFFF")
                c.fill      = PatternFill("solid", fgColor=color)
                c.alignment = Alignment(horizontal="center")

        # ── Feuille "Données" : sert uniquement de source aux graphiques ──
        resume = data["resume"]
        section_title(ws_data, "RÉSUMÉ", NAVY)
        col_header(ws_data, ["Genre", "Nb Cas"], NAVY)
        ws_data.append(["Masculin", resume.get("masculin", 0)])
        ws_data.append(["Féminin",  resume.get("feminin", 0)])
        resume_start_row = ws_data.max_row - 1

        ws_data.append([])
        section_title(ws_data, "TOP COMMUNES", TEAL)
        col_header(ws_data, ["Commune", "Nb Cas"], TEAL)
        communes_start_row = ws_data.max_row + 1
        for r in data["communes"]:
            ws_data.append([r["commune"], r["nb_cas"]])
        communes_end_row = ws_data.max_row

        ws_data.append([])
        section_title(ws_data, "TYPES DE MALADIE", TEAL)
        col_header(ws_data, ["Type", "Nb Cas"], TEAL)
        maladies_start_row = ws_data.max_row + 1
        for r in data["maladies"]:
            ws_data.append([r["site_maladie"], r["nb_cas"]])
        maladies_end_row = ws_data.max_row

        ws_data.append([])
        section_title(ws_data, "CENTRES DE SANTÉ", NAVY)
        col_header(ws_data, ["Centre", "Type", "Nb Cas"], NAVY)
        centres_start_row = ws_data.max_row + 1
        for r in data.get("centres", []):
            ws_data.append([r["nom_centre"], r["type_centre"], r["nb_cas"]])
        centres_end_row = ws_data.max_row

        for idx in range(1, 4):
            ws_data.column_dimensions[get_column_letter(idx)].width = 30

        # ── Feuille "Rapport TB" : uniquement des graphiques ──
        ws_chart.merge_cells("A1:H1")
        header_cell(ws_chart["A1"],
                    f"SENTIO — Rapport TB Tanger · {type_r.capitalize()} · {deb} au {fin}",
                    NAVY, size=13)
        ws_chart.row_dimensions[1].height = 28

        # Diagramme circulaire : répartition par genre
        pie = PieChart()
        pie.title = "Répartition par genre"
        data_ref  = Reference(ws_data, min_col=2, min_row=resume_start_row, max_row=resume_start_row + 1)
        cats_ref  = Reference(ws_data, min_col=1, min_row=resume_start_row, max_row=resume_start_row + 1)
        pie.add_data(data_ref)
        pie.set_categories(cats_ref)
        pie.height, pie.width = 9, 13
        ws_chart.add_chart(pie, "A3")

        # Diagramme à barres : top communes
        if communes_end_row >= communes_start_row:
            bar_c = BarChart()
            bar_c.title = "Top communes"
            bar_c.y_axis.title = "Nb Cas"
            data_ref = Reference(ws_data, min_col=2, min_row=communes_start_row, max_row=communes_end_row)
            cats_ref = Reference(ws_data, min_col=1, min_row=communes_start_row, max_row=communes_end_row)
            bar_c.add_data(data_ref)
            bar_c.set_categories(cats_ref)
            bar_c.height, bar_c.width = 9, 16
            ws_chart.add_chart(bar_c, "A22")

        # Diagramme à barres : types de maladie
        if maladies_end_row >= maladies_start_row:
            bar_m = BarChart()
            bar_m.title = "Types de maladie"
            bar_m.y_axis.title = "Nb Cas"
            data_ref = Reference(ws_data, min_col=2, min_row=maladies_start_row, max_row=maladies_end_row)
            cats_ref = Reference(ws_data, min_col=1, min_row=maladies_start_row, max_row=maladies_end_row)
            bar_m.add_data(data_ref)
            bar_m.set_categories(cats_ref)
            bar_m.height, bar_m.width = 9, 16
            ws_chart.add_chart(bar_m, "A41")

        # Diagramme à barres : centres de santé
        if centres_end_row >= centres_start_row:
            bar_ce = BarChart()
            bar_ce.title = "Centres de santé"
            bar_ce.y_axis.title = "Nb Cas"
            data_ref = Reference(ws_data, min_col=3, min_row=centres_start_row, max_row=centres_end_row)
            cats_ref = Reference(ws_data, min_col=1, min_row=centres_start_row, max_row=centres_end_row)
            bar_ce.add_data(data_ref)
            bar_ce.set_categories(cats_ref)
            bar_ce.height, bar_ce.width = 9, 16
            ws_chart.add_chart(bar_ce, "A60")

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         as_attachment=True, download_name=f"rapport_TB_{type_r}_{deb}.xlsx")

    except ImportError:
        return jsonify({"error": "openpyxl non installé"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Export PDF ────────────────────────────────────────────────────────────────
@rapports_bp.get("/export/pdf")
@jwt_required()
def export_pdf():
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from flask import send_file
        import io
        from ..services.pdf_charts import chart_camembert, chart_barres_h, NAVY as PC_NAVY

        type_r     = request.args.get("type", "hebdomadaire")
        date_debut = request.args.get("date_debut", "")
        date_fin   = request.args.get("date_fin",   "")
        deb, fin   = _get_periode(type_r, date_debut or None, date_fin or None, db)
        data       = _rapport_data(deb, fin)

        buf    = io.BytesIO()
        doc    = SimpleDocTemplate(buf, pagesize=A4, rightMargin=40, leftMargin=40,
                                   topMargin=40, bottomMargin=40)
        styles = getSampleStyleSheet()
        NAVY_C = colors.HexColor("#1A3C6E")
        TEAL_C = colors.HexColor("#329D9C")
        NAVY_HEX, TEAL_HEX = "#1A3C6E", "#329D9C"

        elems = []
        title_style = ParagraphStyle("title", parent=styles["Heading1"],
                                     textColor=NAVY_C, fontSize=16, leading=20, spaceAfter=6)
        sub_style   = ParagraphStyle("sub", parent=styles["Normal"],
                                     textColor=TEAL_C, fontSize=10, spaceAfter=12)
        head_style  = ParagraphStyle("head", parent=styles["Heading2"],
                                     textColor=NAVY_C, fontSize=12, spaceBefore=12, spaceAfter=6)

        elems.append(Paragraph("SENTIO — Rapport Épidémiologique TB Tanger", title_style))
        elems.append(Paragraph(f"{type_r.capitalize()} · Période : {deb} → {fin}", sub_style))
        elems.append(Spacer(1, 12))

        # ── Résumé (diagramme en secteurs Masculin / Féminin) ──
        resume = data["resume"]
        masc, fem = resume.get("masculin", 0), resume.get("feminin", 0)
        if masc + fem > 0:
            elems.append(KeepTogether([
                Paragraph("Résumé", head_style),
                chart_camembert([("Masculin", masc), ("Féminin", fem)], "Répartition par genre"),
            ]))
        elems.append(Spacer(1, 10))

        # ── Top communes (barres horizontales) ──
        if data["communes"]:
            communes = data["communes"][:10]
            elems.append(KeepTogether([
                Paragraph("Top Communes", head_style),
                chart_barres_h([(r["commune"], r["nb_cas"]) for r in communes],
                               "Communes les plus touchées", couleur=TEAL_HEX),
            ]))
        elems.append(Spacer(1, 10))

        # ── Types de maladie (barres horizontales) ──
        if data.get("maladies"):
            elems.append(KeepTogether([
                Paragraph("Types de maladie", head_style),
                chart_barres_h([(r["site_maladie"], r["nb_cas"]) for r in data["maladies"]],
                               "Répartition par type de maladie", couleur=PC_NAVY),
            ]))

        doc.build(elems)
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=True, download_name=f"rapport_TB_{type_r}_{deb}.pdf")

    except ImportError:
        return jsonify({"error": "reportlab/matplotlib non installé"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500
