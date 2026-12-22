from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required
from ..models.database import db
from ..models.prediction import Prediction
from ..services.ml_services import PredicteurTB, resultat_cache
import io

predictions_bp = Blueprint("predictions", __name__)


def _predicteur():
    return PredicteurTB(db.engine)


def _horizon() -> int:
    return request.args.get("horizon", 6, type=int)


def _annees():
    val = request.args.get("annees", "").strip()
    if not val:
        return None
    parts = [p.strip() for p in val.split(",") if p.strip().isdigit()]
    return [int(p) for p in parts] if parts else None


def _n_lags() -> int:
    return max(1, min(12, request.args.get("n_lags", 3, type=int)))


def _run(modele, hor, ann, nl):
    p = _predicteur()
    if modele == "prophet":
        return p.prophet(hor, ann)
    if modele == "sarima":
        return p.sarima(hor, ann)
    if modele == "xgboost":
        return p.xgboost(hor, nl, ann)
    raise ValueError(f"Modèle inconnu : {modele}")


def _persister_prediction(data: dict, modele: str, ann, hor: int):
    """Persiste le résumé de prédiction en base de données."""
    try:
        previsions = data.get("previsions", [])
        if not previsions:
            return
        # Trouver le pic prévu
        def _val(r):
            return +(r.get("yhat") or r.get("nb_cas_prevu") or 0)
        pic = max(previsions, key=_val)
        mois_pic = str(pic.get("ds") or pic.get("date") or "")[:7]
        rec = Prediction(
            modele_utilise=modele,
            annees_train=",".join(str(a) for a in (ann or [2023, 2024, 2025])),
            horizon_mois=hor,
            rmse=data.get("rmse"),
            mae=data.get("mae"),
            mape=data.get("mape"),
            r2=data.get("r2"),
            aic=data.get("aic"),
            mois_pic_prevu=mois_pic,
            valeur_pic_prevue=round(_val(pic)),
        )
        db.session.add(rec)
        db.session.commit()
    except Exception:
        db.session.rollback()


# ── Endpoints de prédiction ───────────────────────────────────────────────────

@predictions_bp.get("/prophet")
@jwt_required()
def prophet():
    # Résultat déjà entraîné au démarrage → réponse immédiate.
    cache = resultat_cache("prophet")
    if cache is not None and "erreur" not in cache:
        return jsonify(cache), 200
    hor, ann = _horizon(), _annees()
    try:
        data = _predicteur().prophet(hor, ann)
        _persister_prediction(data, "prophet", ann, hor)
        return jsonify(data), 200
    except Exception as e:
        return jsonify({"erreur": str(e)}), 200


@predictions_bp.get("/sarima")
@jwt_required()
def sarima():
    # Résultat déjà entraîné au démarrage → réponse immédiate.
    cache = resultat_cache("sarima")
    if cache is not None and "erreur" not in cache:
        return jsonify(cache), 200
    hor, ann = _horizon(), _annees()
    try:
        data = _predicteur().sarima(hor, ann)
        _persister_prediction(data, "sarima", ann, hor)
        return jsonify(data), 200
    except Exception as e:
        return jsonify({"erreur": str(e)}), 200


@predictions_bp.get("/xgboost")
@jwt_required()
def xgboost():
    # Résultat déjà entraîné au démarrage → réponse immédiate.
    cache = resultat_cache("xgboost")
    if cache is not None and "erreur" not in cache:
        return jsonify(cache), 200
    hor, ann, nl = _horizon(), _annees(), _n_lags()
    try:
        data = _predicteur().xgboost(hor, nl, ann)
        _persister_prediction(data, "xgboost", ann, hor)
        return jsonify(data), 200
    except Exception as e:
        return jsonify({"erreur": str(e)}), 200


@predictions_bp.get("/comparer")
@jwt_required()
def comparer():
    try:
        return jsonify(_predicteur().comparer_modeles(_horizon())), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Export Excel ──────────────────────────────────────────────────────────────

@predictions_bp.get("/export/excel")
@jwt_required()
def export_excel():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        from openpyxl.chart import LineChart, Reference
        from datetime import date as dt

        modele = request.args.get("modele", "prophet")
        hor, ann, nl = _horizon(), _annees(), _n_lags()
        data = _run(modele, hor, ann, nl)
        if "erreur" in data:
            return jsonify({"error": data["erreur"]}), 400

        NAVY, TEAL, GRN = "1A3C6E", "329D9C", "27AE60"
        ann_str = ", ".join(str(a) for a in (ann or [2023, 2024, 2025]))

        wb = openpyxl.Workbook()

        def _hdr(ws, titre, sous, color):
            ws.merge_cells("A1:F1")
            ws["A1"] = titre
            ws["A1"].font = Font(bold=True, size=13, color="FFFFFF")
            ws["A1"].fill = PatternFill("solid", fgColor=color)
            ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[1].height = 26
            ws.merge_cells("A2:F2")
            ws["A2"] = sous
            ws["A2"].font = Font(italic=True, size=10, color="FFFFFF")
            ws["A2"].fill = PatternFill("solid", fgColor=TEAL)
            ws.row_dimensions[2].height = 18

        def _col_hdr(ws, hdrs, row, color):
            for c, h in enumerate(hdrs, 1):
                cell = ws.cell(row=row, column=c, value=h.upper().replace("_", " "))
                cell.font = Font(bold=True, color="FFFFFF", size=10)
                cell.fill = PatternFill("solid", fgColor=color)
                cell.alignment = Alignment(horizontal="center")

        def _rows(ws, data_list, hdrs, start):
            for ri, r in enumerate(data_list, start):
                for ci, key in enumerate(hdrs, 1):
                    val = r.get(key)
                    if isinstance(val, float):
                        val = round(val, 3)
                    ws.cell(row=ri, column=ci, value=val)

        # ── Feuille 1 : Métriques ──
        ws1 = wb.active
        ws1.title = "Métriques"
        _hdr(ws1, f"SENTIO — Prédictions TB Tanger · {data['methode']}",
             f"Données : {ann_str}  |  Horizon : {hor} mois  |  Généré le {dt.today()}", NAVY)

        metrics = [
            ("Modèle", data.get("methode", "")),
            ("Années entraînement", ann_str),
            ("Horizon prévision (mois)", str(hor)),
            ("Nb points historiques", str(len(data.get("historique", [])))),
            ("RMSE", str(data.get("rmse", "—"))),
            ("MAE",  str(data.get("mae",  "—"))),
            ("MAPE (%)", str(data.get("mape", "—"))),
            ("R²",   str(data.get("r2",   "—"))),
        ]
        if "aic"       in data: metrics.append(("AIC",       str(data["aic"])))
        if "bic"       in data: metrics.append(("BIC",       str(data["bic"])))
        if "n_lags"    in data: metrics.append(("N Lags",    str(data["n_lags"])))
        if "n_amorce"  in data: metrics.append(("Mois de démarrage exclus", str(data["n_amorce"])))
        # ── Validation hors-échantillon (backtest) ──
        if data.get("n_test"):
            metrics.append(("— Validation (test sur %s mois) —" % data["n_test"], ""))
            metrics.append(("RMSE Test",  str(data.get("rmse_test", "—"))))
            metrics.append(("MAE Test",   str(data.get("mae_test",  "—"))))
            metrics.append(("MAPE Test (%)", str(data.get("mape_test", "—"))))
            metrics.append(("R² Test",    str(data.get("r2_test",   "—"))))

        ws1.cell(row=4, column=1, value="PARAMÈTRE").font = Font(bold=True, color="FFFFFF")
        ws1.cell(row=4, column=1).fill = PatternFill("solid", fgColor=NAVY)
        ws1.cell(row=4, column=2, value="VALEUR").font = Font(bold=True, color="FFFFFF")
        ws1.cell(row=4, column=2).fill = PatternFill("solid", fgColor=NAVY)
        for ri, (k, v) in enumerate(metrics, 5):
            ws1.cell(row=ri, column=1, value=k)
            ws1.cell(row=ri, column=2, value=v)
            if ri % 2 == 0:
                for ci in [1, 2]:
                    ws1.cell(row=ri, column=ci).fill = PatternFill("solid", fgColor="EEF8F2")
        ws1.column_dimensions["A"].width = 28
        ws1.column_dimensions["B"].width = 30

        # ── Feuille 2 : Prévisions ──
        ws2 = wb.create_sheet("Prévisions")
        previsions = data.get("previsions", [])
        _hdr(ws2, f"Prévisions futures — {data['methode']}",
             f"Horizon {hor} mois à partir des données {ann_str}", TEAL)
        if previsions:
            h2 = list(previsions[0].keys())
            _col_hdr(ws2, h2, 4, TEAL)
            _rows(ws2, previsions, h2, 5)
            for ci in range(1, len(h2) + 1):
                ws2.column_dimensions[get_column_letter(ci)].width = 22

        # ── Feuille 3 : Historique & Résidus ──
        ws3 = wb.create_sheet("Historique & Résidus")
        historique = data.get("historique", [])
        _hdr(ws3, f"Historique réel vs prédit — {data['methode']}",
             "Résidus = Réel − Prédit", NAVY)
        if historique:
            h3 = list(historique[0].keys())
            _col_hdr(ws3, h3, 4, NAVY)
            _rows(ws3, historique, h3, 5)
            for ci in range(1, len(h3) + 1):
                ws3.column_dimensions[get_column_letter(ci)].width = 20

            # ── Feuille 4 : Graphique (courbe réel vs prédit) ──
            if "y_reel" in h3 and "yhat" in h3 and "ds" in h3:
                last_row = 4 + len(historique)
                col_ds   = h3.index("ds") + 1
                chart = LineChart()
                chart.title = "Cas réels vs cas prédits"
                chart.y_axis.title = "Nombre de cas"
                chart.x_axis.title = "Mois"
                for nom in ("y_reel", "yhat"):
                    col = h3.index(nom) + 1
                    ref = Reference(ws3, min_col=col, min_row=4, max_row=last_row)
                    chart.add_data(ref, titles_from_data=True)
                cats = Reference(ws3, min_col=col_ds, min_row=5, max_row=last_row)
                chart.set_categories(cats)
                chart.height, chart.width = 10, 24
                ws4 = wb.create_sheet("Graphique")
                ws4.add_chart(chart, "B2")

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"predictions_{modele}_horizon{hor}_{dt.today()}.xlsx")

    except ImportError:
        return jsonify({"error": "openpyxl non installé"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Export PDF ────────────────────────────────────────────────────────────────

@predictions_bp.get("/export/pdf")
@jwt_required()
def export_pdf():
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                        Paragraph, Spacer, KeepTogether)
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from datetime import date as dt
        from ..services.pdf_charts import chart_prevision

        modele = request.args.get("modele", "prophet")
        hor, ann, nl = _horizon(), _annees(), _n_lags()
        data = _run(modele, hor, ann, nl)
        if "erreur" in data:
            return jsonify({"error": data["erreur"]}), 400

        NAVY_C = colors.HexColor("#1A3C6E")
        TEAL_C = colors.HexColor("#329D9C")
        LITE_C = colors.HexColor("#EEF8F2")

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4,
                                 rightMargin=40, leftMargin=40,
                                 topMargin=40,   bottomMargin=40)
        stl  = getSampleStyleSheet()
        P    = lambda name, **kw: ParagraphStyle(name, parent=stl["Normal"], **kw)

        title_s = P("t", textColor=NAVY_C, fontSize=16, leading=20, fontName="Helvetica-Bold", spaceAfter=4)
        sub_s   = P("s", textColor=TEAL_C, fontSize=10, spaceAfter=10)
        head_s  = P("h", textColor=NAVY_C, fontSize=12, fontName="Helvetica-Bold",
                    spaceBefore=12, spaceAfter=6)
        note_s  = P("n", textColor=colors.HexColor("#4a6070"), fontSize=9, spaceAfter=4)

        ann_str = ", ".join(str(a) for a in (ann or [2023, 2024, 2025]))
        elems   = []

        elems.append(Paragraph("SENTIO — Rapport de prédictions épidémiologiques TB Tanger", title_s))
        elems.append(Paragraph(
            f"Modèle : <b>{data['methode']}</b>  ·  Données : {ann_str}  "
            f"·  Horizon : {hor} mois  ·  Généré le {dt.today()}", sub_s))
        elems.append(Spacer(1, 8))

        # ── Métriques ──
        elems.append(Paragraph("Métriques d'évaluation", head_s))
        m_labels = ["RMSE", "MAE", "MAPE", "R²"]
        m_values = [str(data.get("rmse","—")), str(data.get("mae","—")),
                    str(data.get("mape","—"))+"%", str(data.get("r2","—"))]
        if "aic" in data:
            m_labels += ["AIC", "BIC"]
            m_values += [str(data.get("aic","—")), str(data.get("bic","—"))]
        if data.get("n_test"):
            m_labels += ["RMSE test", "MAPE test", "R² test"]
            m_values += [str(data.get("rmse_test", "—")),
                         str(data.get("mape_test", "—")) + "%",
                         str(data.get("r2_test", "—"))]

        mt = Table([m_labels, m_values], hAlign="LEFT")
        mt.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), NAVY_C),
            ("TEXTCOLOR",     (0,0), (-1,0), colors.white),
            ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
            ("BACKGROUND",    (0,1), (-1,1), LITE_C),
            ("FONTSIZE",      (0,0), (-1,-1), 9),
            ("GRID",          (0,0), (-1,-1), 0.4, colors.HexColor("#D0E8E4")),
            ("ALIGN",         (0,0), (-1,-1), "CENTER"),
            ("TOPPADDING",    (0,0), (-1,-1), 5),
            ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ]))
        elems.append(mt)
        elems.append(Spacer(1, 10))

        # ── Graphique : cas observés (historique) + cas prévus ──
        historique = data.get("historique", [])
        previsions = data.get("previsions", [])
        if historique or previsions:
            elems.append(KeepTogether([
                Paragraph("Visualisation", head_s),
                chart_prevision(historique, previsions),
            ]))
            elems.append(Spacer(1, 10))

        # ── Prévisions ──
        elems.append(Paragraph(f"Prévisions futures ({len(previsions)} mois)", head_s))
        if previsions:
            hdrs = list(previsions[0].keys())
            rows = [[h.upper().replace("_"," ") for h in hdrs]]
            for r in previsions:
                rows.append([
                    str(round(r.get(h,0),1) if isinstance(r.get(h),float) else r.get(h,"—"))
                    for h in hdrs
                ])
            cw = (A4[0] - 80) / len(hdrs)
            pt = Table(rows, colWidths=[cw]*len(hdrs), repeatRows=1)
            pt.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), TEAL_C),
                ("TEXTCOLOR",     (0,0), (-1,0), colors.white),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 8),
                ("ROWBACKGROUNDS",(0,1), (-1,-1), [colors.white, LITE_C]),
                ("GRID",          (0,0), (-1,-1), 0.4, colors.HexColor("#D0E8E4")),
                ("ALIGN",         (0,0), (-1,-1), "CENTER"),
                ("TOPPADDING",    (0,0), (-1,-1), 4),
                ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ]))
            elems.append(pt)

        # ── Note interprétation (basée sur la validation hors-échantillon si dispo) ──
        if data.get("n_test"):
            mape = data.get("mape_test", 100)
            r2   = data.get("r2_test", 0)
            src  = f"validation sur {data['n_test']} mois"
        else:
            mape = data.get("mape", 100)
            r2   = data.get("r2", 0)
            src  = "ajustement"
        # R² ≤ 0 (historique ou validation) : le modèle ne fait pas mieux qu'une moyenne
        sans_apport = any(v is not None and v <= 0 for v in (data.get("r2"), data.get("r2_test")))
        qual = "Limitée" if sans_apport else "Bonne" if mape <= 10 else "Correcte" if mape <= 20 else "À améliorer"
        elems.append(Spacer(1, 10))
        elems.append(Paragraph(
            f"Interprétation ({src}) : MAPE = {mape}% · R² = {r2} → Fiabilité {qual}.", note_s))
        if data.get("n_amorce"):
            elems.append(Paragraph(
                f"RMSE, MAE, MAPE et R² sont calculés sans les {data['n_amorce']} premiers mois, "
                "nécessaires au démarrage du modèle.", note_s))
        if sans_apport:
            elems.append(Paragraph(
                "Un R² nul ou négatif signifie que, sur la période mesurée, le modèle ne fait pas "
                "mieux qu'une simple moyenne : la prévision est à interpréter avec prudence.", note_s))

        doc.build(elems)
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf", as_attachment=True,
                         download_name=f"predictions_{modele}_horizon{hor}_{dt.today()}.pdf")

    except ImportError:
        return jsonify({"error": "reportlab non installé"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500
