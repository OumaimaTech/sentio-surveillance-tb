from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required
from ..models.database import db
from ..models.anomalie import Anomalie
from ..services.ml_services import DetecteurAnomalies, resultat_cache
import io

anomalies_bp = Blueprint("anomalies", __name__)


def _detecteur():
    return DetecteurAnomalies(db.engine)


def _params():
    annees_raw = request.args.get("annees", "").strip()
    annees = [int(a) for a in annees_raw.split(",") if a.strip().isdigit()] if annees_raw else None
    return {
        "contamination": request.args.get("contamination", 0.05,  type=float),
        "seuil_z":       request.args.get("seuil_z",       1.5,   type=float),
        "k":             request.args.get("k",              0.5,   type=float),
        "h":             request.args.get("h",              5.0,   type=float),
        "annees":        annees,
        "site_maladie":  request.args.get("site_maladie",  "").strip() or None,
    }


def _run(methode, p):
    d = _detecteur()
    ann = p.get("annees")
    sm  = p.get("site_maladie")
    if methode == "isolation-forest":
        return d.isolation_forest(p["contamination"], ann, sm), \
               f"contamination={p['contamination']*100:.0f}%"
    if methode == "zscore":
        return d.zscore(p["seuil_z"], ann, sm), f"seuil σ={p['seuil_z']}"
    if methode == "cusum":
        return d.cusum(p["k"], p["h"], ann, sm), f"k={p['k']}, h={p['h']}"
    raise ValueError(f"Méthode inconnue : {methode}")


def _persister_anomalies(data: dict, methode: str, p: dict):
    """Persiste les anomalies détectées en base de données."""
    try:
        for a in data.get("anomalies", []):
            rec = Anomalie(
                methode=methode,
                annee=p["annees"][0] if p.get("annees") and len(p["annees"]) == 1 else None,
                site_maladie=p.get("site_maladie"),
                mois_anomalie=str(a.get("date", ""))[:7],
                nb_cas=a.get("nb_cas"),
                score=a.get("score") or a.get("zscore") or a.get("cusum_pos"),
                niveau_criticite=a.get("niveau_criticite", "vert"),
                contamination=p.get("contamination") if methode == "isolation-forest" else None,
                seuil_z=p.get("seuil_z") if methode == "zscore" else None,
                cusum_k=p.get("k") if methode == "cusum" else None,
                cusum_h=p.get("h") if methode == "cusum" else None,
            )
            db.session.merge(rec) if False else db.session.add(rec)
        db.session.commit()
    except Exception:
        db.session.rollback()


# ── Rapport complet ───────────────────────────────────────────────────────────
@anomalies_bp.get("/rapport")
@jwt_required()
def rapport():
    p = _params()
    # Réglages par défaut (sensibilité moyenne, toutes années) → on sert le
    # résultat déjà entraîné au démarrage, sans tout recalculer.
    if (not p.get("annees") and not p.get("site_maladie")
            and abs(p["seuil_z"] - 1.5) < 1e-6):
        cache = resultat_cache("anomalies")
        if cache is not None and "erreur" not in cache:
            return jsonify(cache), 200
    try:
        result = _detecteur().rapport_complet(
            p["contamination"], p["seuil_z"], p["k"], p["h"],
            p.get("annees"), p.get("site_maladie")
        )
        # Persistance des anomalies détectées
        for methode, key in [("isolation-forest","isolation_forest"),("zscore","zscore"),("cusum","cusum")]:
            if key in result:
                _persister_anomalies(result[key], methode, p)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Méthodes individuelles ────────────────────────────────────────────────────
@anomalies_bp.get("/isolation-forest")
@jwt_required()
def isolation_forest():
    try:
        return jsonify(_detecteur().isolation_forest(_params()["contamination"])), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@anomalies_bp.get("/zscore")
@jwt_required()
def zscore():
    try:
        return jsonify(_detecteur().zscore(_params()["seuil_z"])), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@anomalies_bp.get("/cusum")
@jwt_required()
def cusum():
    p = _params()
    try:
        return jsonify(_detecteur().cusum(p["k"], p["h"])), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Export Excel ──────────────────────────────────────────────────────────────
@anomalies_bp.get("/export/excel")
@jwt_required()
def export_excel():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        from openpyxl.chart import BarChart, Reference
        from datetime import date

        methode = request.args.get("methode", "isolation-forest")
        p = _params()
        data, param_str = _run(methode, p)

        NAVY, TEAL, RED, LITE = "1A3C6E", "329D9C", "E74C3C", "EEF8F2"

        wb = openpyxl.Workbook()

        def _header(ws, titre, sous_titre, color):
            ws.merge_cells("A1:F1")
            ws["A1"] = titre
            ws["A1"].font = Font(bold=True, size=13, color="FFFFFF")
            ws["A1"].fill = PatternFill("solid", fgColor=color)
            ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[1].height = 26
            ws.merge_cells("A2:F2")
            ws["A2"] = sous_titre
            ws["A2"].font = Font(italic=True, size=10, color="FFFFFF")
            ws["A2"].fill = PatternFill("solid", fgColor=TEAL)
            ws.row_dimensions[2].height = 18

        def _col_headers(ws, headers, row, color):
            for col, h in enumerate(headers, 1):
                c = ws.cell(row=row, column=col, value=h.upper().replace("_", " "))
                c.font = Font(bold=True, color="FFFFFF", size=10)
                c.fill = PatternFill("solid", fgColor=color)
                c.alignment = Alignment(horizontal="center")

        def _write_rows(ws, rows_data, headers, start_row, anom_key=None, anom_val=None):
            for ri, r in enumerate(rows_data, start_row):
                is_anom = anom_key and r.get(anom_key) == anom_val
                for ci, key in enumerate(headers, 1):
                    val = r.get(key)
                    if isinstance(val, float):
                        val = round(val, 4)
                    cell = ws.cell(row=ri, column=ci, value=val)
                    if is_anom:
                        cell.fill = PatternFill("solid", fgColor="FFE8E8")

        serie     = data.get("serie", [])
        anomalies = data.get("anomalies", [])
        nb        = data["nb_anomalies"]
        total     = len(serie)
        taux      = f"{nb/max(total,1)*100:.1f}%"

        # ── Feuille 1 : Série complète ──
        ws1 = wb.active
        ws1.title = "Série complète"
        _header(ws1,
                f"SENTIO — Détection d'anomalies · {data['methode']}",
                f"Paramètres : {param_str}  |  Anomalies : {nb}/{total} ({taux})  |  Date : {date.today()}",
                NAVY)
        if serie:
            h1 = list(serie[0].keys())
            _col_headers(ws1, h1, 4, NAVY)
            anom_key = "anomalie"
            anom_val = -1 if methode == "isolation-forest" else True
            _write_rows(ws1, serie, h1, 5, anom_key, anom_val)

        # ── Feuille 2 : Anomalies uniquement ──
        ws2 = wb.create_sheet("Anomalies détectées")
        _header(ws2,
                f"Anomalies — {data['methode']} ({nb} détectées)",
                f"Paramètres : {param_str}  |  Taux : {taux}",
                RED)
        if anomalies:
            h2 = list(anomalies[0].keys())
            _col_headers(ws2, h2, 4, RED)
            _write_rows(ws2, anomalies, h2, 5)
        else:
            ws2["A4"] = "Aucune anomalie détectée avec ces paramètres."

        # ── Feuille 3 : Graphique (diagramme à barres des cas par mois) ──
        if serie:
            col_nb   = h1.index("nb_cas") + 1
            col_date = h1.index("date") + 1
            last_row = 4 + len(serie)
            chart = BarChart()
            chart.title = "Évolution mensuelle des cas"
            chart.y_axis.title = "Nombre de cas"
            chart.x_axis.title = "Mois"
            data_ref = Reference(ws1, min_col=col_nb, min_row=4, max_row=last_row)
            cats_ref = Reference(ws1, min_col=col_date, min_row=5, max_row=last_row)
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(cats_ref)
            chart.height, chart.width = 10, 24
            ws3 = wb.create_sheet("Graphique")
            ws3.add_chart(chart, "B2")

        # Largeurs colonnes
        for ws in [ws1, ws2]:
            for idx, _ in enumerate(ws.columns, 1):
                ws.column_dimensions[get_column_letter(idx)].width = 22

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        fname = f"anomalies_{methode}_{date.today()}.xlsx"
        return send_file(buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True, download_name=fname)

    except ImportError:
        return jsonify({"error": "openpyxl non installé"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Export PDF ────────────────────────────────────────────────────────────────
@anomalies_bp.get("/export/pdf")
@jwt_required()
def export_pdf():
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                        Paragraph, Spacer, KeepTogether)
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from datetime import date
        from ..services.pdf_charts import chart_serie_anomalies

        methode = request.args.get("methode", "isolation-forest")
        p = _params()
        data, param_str = _run(methode, p)

        NAVY_C = colors.HexColor("#1A3C6E")
        TEAL_C = colors.HexColor("#329D9C")
        RED_C  = colors.HexColor("#E74C3C")
        LITE_C = colors.HexColor("#EEF8F2")

        buf  = io.BytesIO()
        doc  = SimpleDocTemplate(buf, pagesize=A4,
                                  rightMargin=40, leftMargin=40,
                                  topMargin=40,   bottomMargin=40)
        stl  = getSampleStyleSheet()
        T    = lambda name, **kw: ParagraphStyle(name, parent=stl["Normal"], **kw)

        title_s = T("ti", textColor=NAVY_C, fontSize=16, leading=20, fontName="Helvetica-Bold", spaceAfter=4)
        sub_s   = T("su", textColor=TEAL_C, fontSize=10, spaceAfter=10)
        head_s  = T("he", textColor=NAVY_C, fontSize=12, fontName="Helvetica-Bold",
                    spaceBefore=12, spaceAfter=6)
        body_s  = T("bo", fontSize=9, spaceAfter=4)

        serie     = data.get("serie", [])
        anomalies = data.get("anomalies", [])
        nb        = data["nb_anomalies"]
        total     = len(serie)

        elems = []
        elems.append(Paragraph("SENTIO — Rapport de détection d'anomalies TB Tanger", title_s))
        elems.append(Paragraph(
            f"Méthode : <b>{data['methode']}</b>  ·  Paramètres : {param_str}  "
            f"·  Généré le {date.today()}", sub_s))
        elems.append(Spacer(1, 8))

        # Résumé
        elems.append(Paragraph("Résumé", head_s))
        sum_rows = [
            ["Méthode", data["methode"]],
            ["Paramètres", param_str],
            ["Points analysés", str(total)],
            ["Anomalies détectées", str(nb)],
            ["Taux d'anomalie", f"{nb/max(total,1)*100:.1f}%"],
        ]
        ts = Table(sum_rows, hAlign="LEFT", colWidths=[160, 300])
        ts.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (0,-1), NAVY_C),
            ("TEXTCOLOR",  (0,0), (0,-1), colors.white),
            ("FONTNAME",   (0,0), (0,-1), "Helvetica-Bold"),
            ("BACKGROUND", (1,0), (1,-1), LITE_C),
            ("GRID",       (0,0), (-1,-1), 0.4, colors.HexColor("#D0E8E4")),
            ("FONTSIZE",   (0,0), (-1,-1), 9),
            ("TOPPADDING", (0,0), (-1,-1), 5),
            ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ]))
        elems.append(ts)
        elems.append(Spacer(1, 12))

        # ── Graphique : cas par mois, mois inhabituels en rouge ──
        if serie:
            dates_anom = {str(a.get("date"))[:7] for a in anomalies}
            elems.append(KeepTogether([
                Paragraph("Visualisation", head_s),
                chart_serie_anomalies(serie, dates_anom),
            ]))
            elems.append(Spacer(1, 12))

        # Tableau anomalies
        elems.append(Paragraph(f"Anomalies détectées ({nb})", head_s))
        if anomalies:
            hdrs = list(anomalies[0].keys())
            rows = [[h.upper().replace("_"," ") for h in hdrs]]
            for r in anomalies:
                rows.append([
                    str(round(r.get(h,0), 3) if isinstance(r.get(h), float) else r.get(h,"—"))
                    for h in hdrs
                ])
            col_w = (A4[0] - 80) / len(hdrs)
            at = Table(rows, colWidths=[col_w]*len(hdrs), repeatRows=1)
            at.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), RED_C),
                ("TEXTCOLOR",     (0,0), (-1,0), colors.white),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 8),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [colors.white, colors.HexColor("#FFF0F0")]),
                ("GRID",          (0,0), (-1,-1), 0.4, colors.HexColor("#F0C0C0")),
                ("ALIGN",         (0,0), (-1,-1), "CENTER"),
                ("TOPPADDING",    (0,0), (-1,-1), 4),
                ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ]))
            elems.append(at)
        else:
            elems.append(Paragraph("Aucune anomalie détectée avec ces paramètres.", body_s))

        doc.build(elems)
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf", as_attachment=True,
                         download_name=f"anomalies_{methode}_{date.today()}.pdf")

    except ImportError:
        return jsonify({"error": "reportlab non installé"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500
