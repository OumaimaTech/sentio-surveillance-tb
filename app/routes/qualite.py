import os, subprocess, sys
from flask import Blueprint, jsonify, request, send_file, current_app
from flask_jwt_extended import jwt_required, get_jwt
from sqlalchemy import text
from ..models.database import db
from werkzeug.utils import secure_filename
from ..services.ml_services import vider_cache_modeles
import io

qualite_bp = Blueprint("qualite", __name__)


# ── Indicateurs de qualité complets ──────────────────────────────────────────
@qualite_bp.get("/indicateurs")
@jwt_required()
def indicateurs():
    r = db.session.execute(text("""
        SELECT
            COUNT(*)                                                           AS total_cas,
            COUNT(CASE WHEN p.age IS NULL THEN 1 END)                         AS manque_age,
            COUNT(CASE WHEN p.genre IS NULL THEN 1 END)                       AS manque_genre,
            COUNT(CASE WHEN m.site_maladie = 'Non spécifié' THEN 1 END)       AS manque_site,
            COUNT(CASE WHEN c.nom_centre = 'Centre non spécifié' THEN 1 END)  AS manque_centre,
            COUNT(CASE WHEN a.type_antecedent = 'Inconnu' THEN 1 END)         AS antecedent_inconnu,
            COUNT(CASE WHEN p.age < 0 OR p.age > 110 THEN 1 END)              AS age_incoherent,
            COUNT(CASE WHEN t.annee < 2023 OR t.annee > 2025 THEN 1 END)      AS date_hors_periode,
            COUNT(DISTINCT f.id_cas)                                           AS cas_distincts,
            COUNT(DISTINCT t.annee)                                            AS nb_annees,
            MIN(t.date_diagnostic)                                             AS date_min,
            MAX(t.date_diagnostic)                                             AS date_max
        FROM fait_cas_tb f
        LEFT JOIN dim_patient      p ON f.id_patient    = p.id_patient
        LEFT JOIN dim_temps        t ON f.id_temps      = t.id_temps
        LEFT JOIN dim_maladie      m ON f.id_maladie    = m.id_maladie
        LEFT JOIN dim_centre_sante c ON f.id_centre     = c.id_centre
        LEFT JOIN dim_antecedents  a ON f.id_antecedent = a.id_antecedent
    """)).mappings().one()

    total = int(r["total_cas"] or 1)

    def pct_ok(manq): return round(100 - 100 * int(manq or 0) / total, 1)

    champs = {
        "age":        pct_ok(r["manque_age"]),
        "genre":      pct_ok(r["manque_genre"]),
        "site":       pct_ok(r["manque_site"]),
        "centre":     pct_ok(r["manque_centre"]),
        "antecedent": pct_ok(r["antecedent_inconnu"]),
    }
    score = round(sum(champs.values()) / len(champs), 1)

    return jsonify({
        "total_cas":          total,
        "cas_distincts":      int(r["cas_distincts"] or 0),
        "nb_annees":          int(r["nb_annees"] or 0),
        "date_min":           str(r["date_min"]) if r["date_min"] else None,
        "date_max":           str(r["date_max"]) if r["date_max"] else None,
        "score_global":       score,
        "completude":         champs,
        "incoherences": {
            "age_incoherent":    int(r["age_incoherent"] or 0),
            "date_hors_periode": int(r["date_hors_periode"] or 0),
            "site_non_specifie": int(r["manque_site"] or 0),
            "centre_non_specifie": int(r["manque_centre"] or 0),
        },
    }), 200


# ── Statistiques par année (pour graphique) ───────────────────────────────────
@qualite_bp.get("/par-annee")
@jwt_required()
def par_annee():
    rows = db.session.execute(text("""
        SELECT t.annee,
               COUNT(*) AS total,
               COUNT(CASE WHEN p.age IS NULL THEN 1 END)                       AS manque_age,
               COUNT(CASE WHEN m.site_maladie = 'Non spécifié' THEN 1 END)    AS manque_site,
               COUNT(CASE WHEN c.nom_centre = 'Centre non spécifié' THEN 1 END) AS manque_centre
        FROM fait_cas_tb f
        JOIN dim_temps        t ON f.id_temps      = t.id_temps
        LEFT JOIN dim_patient      p ON f.id_patient = p.id_patient
        LEFT JOIN dim_maladie      m ON f.id_maladie = m.id_maladie
        LEFT JOIN dim_centre_sante c ON f.id_centre  = c.id_centre
        GROUP BY t.annee ORDER BY t.annee
    """)).mappings().all()

    result = []
    for r in rows:
        total = int(r["total"] or 1)
        result.append({
            "annee": r["annee"],
            "total": total,
            "pct_age_ok":    round(100 - 100 * int(r["manque_age"]    or 0) / total, 1),
            "pct_site_ok":   round(100 - 100 * int(r["manque_site"]   or 0) / total, 1),
            "pct_centre_ok": round(100 - 100 * int(r["manque_centre"] or 0) / total, 1),
        })
    return jsonify(result), 200


# ── Aperçu données nettoyées ──────────────────────────────────────────────────
@qualite_bp.get("/apercu")
@jwt_required()
def apercu():
    date_deb   = request.args.get("date_deb",  "")
    date_fin   = request.args.get("date_fin",  "")
    centre     = request.args.get("centre",    "")
    maladie    = request.args.get("maladie",   "")
    commune    = request.args.get("commune",   "")
    genre      = request.args.get("genre",     "")
    antecedent = request.args.get("antecedent","")
    annee      = request.args.get("annee",     type=int)
    limit      = request.args.get("limit", 300, type=int)

    conds, params = [], {}
    if date_deb:   conds.append("t.date_diagnostic >= :deb");  params["deb"]   = date_deb
    if date_fin:   conds.append("t.date_diagnostic <= :fin");  params["fin"]   = date_fin
    if annee:      conds.append("t.annee = :annee");            params["annee"] = annee
    if centre:     conds.append("c.nom_centre ILIKE :centre");  params["centre"] = f"%{centre}%"
    if maladie:    conds.append("m.site_maladie ILIKE :mal");   params["mal"]   = f"%{maladie}%"
    if commune:    conds.append("l.commune ILIKE :commune");    params["commune"] = f"%{commune}%"
    if genre:      conds.append("p.genre = :genre");            params["genre"] = genre
    if antecedent: conds.append("a.type_antecedent ILIKE :ant");params["ant"]   = f"%{antecedent}%"

    where = ("WHERE " + " AND ".join(conds)) if conds else ""

    rows = db.session.execute(text(f"""
        SELECT t.date_diagnostic::text AS date,
               c.nom_centre           AS centre,
               m.site_maladie         AS maladie,
               p.genre, p.tranche_age,
               a.type_antecedent      AS antecedent,
               l.commune
        FROM fait_cas_tb f
        JOIN dim_temps        t ON f.id_temps      = t.id_temps
        JOIN dim_centre_sante c ON f.id_centre     = c.id_centre
        JOIN dim_maladie      m ON f.id_maladie    = m.id_maladie
        JOIN dim_patient      p ON f.id_patient    = p.id_patient
        JOIN dim_antecedents  a ON f.id_antecedent = a.id_antecedent
        JOIN dim_lieu         l ON f.id_lieu       = l.id_lieu
        {where}
        ORDER BY t.date_diagnostic DESC
        LIMIT :limit
    """), {**params, "limit": limit}).mappings().all()

    return jsonify([dict(r) for r in rows]), 200


# ── Export Excel du tableau aperçu ───────────────────────────────────────────
@qualite_bp.get("/export/excel")
@jwt_required()
def export_excel():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from flask import send_file
        import io

        # Récupérer les données avec les mêmes filtres
        date_deb   = request.args.get("date_deb",   "")
        date_fin   = request.args.get("date_fin",   "")
        annee      = request.args.get("annee",      type=int)
        commune    = request.args.get("commune",    "")
        centre     = request.args.get("centre",     "")
        maladie    = request.args.get("maladie",    "")
        genre      = request.args.get("genre",      "")
        antecedent = request.args.get("antecedent", "")

        conds, params = [], {}
        if date_deb:   conds.append("t.date_diagnostic >= :deb");   params["deb"]   = date_deb
        if date_fin:   conds.append("t.date_diagnostic <= :fin");   params["fin"]   = date_fin
        if annee:      conds.append("t.annee = :annee");             params["annee"] = annee
        if centre:     conds.append("c.nom_centre ILIKE :centre");   params["centre"] = f"%{centre}%"
        if maladie:    conds.append("m.site_maladie ILIKE :mal");    params["mal"]   = f"%{maladie}%"
        if commune:    conds.append("l.commune ILIKE :commune");     params["commune"] = f"%{commune}%"
        if genre:      conds.append("p.genre = :genre");             params["genre"] = genre
        if antecedent: conds.append("a.type_antecedent ILIKE :ant"); params["ant"]   = f"%{antecedent}%"

        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        rows = db.session.execute(text(f"""
            SELECT t.date_diagnostic::text AS date,
                   t.annee, t.semaine,
                   l.commune, c.nom_centre AS centre,
                   m.site_maladie AS type_tb, p.genre,
                   p.tranche_age, p.age,
                   a.type_antecedent AS antecedent
            FROM fait_cas_tb f
            JOIN dim_temps        t ON f.id_temps      = t.id_temps
            JOIN dim_centre_sante c ON f.id_centre     = c.id_centre
            JOIN dim_maladie      m ON f.id_maladie    = m.id_maladie
            JOIN dim_patient      p ON f.id_patient    = p.id_patient
            JOIN dim_antecedents  a ON f.id_antecedent = a.id_antecedent
            JOIN dim_lieu         l ON f.id_lieu       = l.id_lieu
            {where}
            ORDER BY t.date_diagnostic DESC
        """), params).mappings().all()

        # Construire le résumé des filtres
        filtres_info = []
        if annee:      filtres_info.append(f"Année : {annee}")
        if date_deb:   filtres_info.append(f"Du : {date_deb}")
        if date_fin:   filtres_info.append(f"Au : {date_fin}")
        if commune:    filtres_info.append(f"Commune : {commune}")
        if centre:     filtres_info.append(f"Centre : {centre}")
        if maladie:    filtres_info.append(f"Type TB : {maladie}")
        if genre:      filtres_info.append(f"Genre : {genre}")
        if antecedent: filtres_info.append(f"Antécédent : {antecedent}")
        if not filtres_info: filtres_info = ["Aucun filtre (toutes les données)"]

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Données TB"

        NAVY_HEX  = "1A3C6E"
        TEAL_HEX  = "329D9C"
        LIGHT_HEX = "EEF8F2"

        # ── Titre ──
        ws.merge_cells("A1:J1")
        ws["A1"] = "SENTIO — Données TB Tanger — Export qualité des données"
        ws["A1"].font      = Font(bold=True, size=14, color="FFFFFF")
        ws["A1"].fill      = PatternFill("solid", fgColor=NAVY_HEX)
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 28

        # ── Filtres appliqués ──
        ws.merge_cells("A2:J2")
        ws["A2"] = "Filtres : " + " | ".join(filtres_info)
        ws["A2"].font      = Font(italic=True, size=10, color="FFFFFF")
        ws["A2"].fill      = PatternFill("solid", fgColor=TEAL_HEX)
        ws["A2"].alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[2].height = 20

        # ── Nb résultats ──
        ws.merge_cells("A3:J3")
        ws["A3"] = f"Total : {len(rows)} enregistrements"
        ws["A3"].font = Font(bold=True, size=10, color="4A6070")
        ws.row_dimensions[3].height = 18

        # ── En-têtes ──
        headers = ["Date diagnostic", "Année", "Semaine", "Commune", "Centre de santé",
                   "Type TB", "Genre", "Tranche d'âge", "Âge", "Antécédent"]
        ws.append([])  # ligne vide
        ws.append(headers)
        header_row = 5
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=header_row, column=col)
            cell.font      = Font(bold=True, size=10, color="FFFFFF")
            cell.fill      = PatternFill("solid", fgColor=NAVY_HEX)
            cell.alignment = Alignment(horizontal="center")

        # ── Données ──
        for i, r in enumerate(rows):
            ws.append([
                r["date"], r["annee"], r["semaine"],
                r["commune"], r["centre"], r["type_tb"],
                r["genre"], r["tranche_age"], r["age"],
                r["antecedent"],
            ])
            if i % 2 == 0:
                for col in range(1, 11):
                    ws.cell(row=header_row + 1 + i, column=col).fill = PatternFill("solid", fgColor=LIGHT_HEX)

        # ── Largeurs colonnes ──
        widths = [16, 8, 10, 22, 30, 22, 12, 14, 8, 28]
        for col, w in enumerate(widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = w

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        filename = f"qualite_TB_{date_deb or 'tout'}_{date_fin or 'tout'}.xlsx"
        return send_file(buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=filename)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Export PDF du tableau aperçu ──────────────────────────────────────────────
@qualite_bp.get("/export/pdf")
@jwt_required()
def export_pdf():
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from flask import send_file
        import io

        date_deb   = request.args.get("date_deb",   "")
        date_fin   = request.args.get("date_fin",   "")
        annee      = request.args.get("annee",      type=int)
        commune    = request.args.get("commune",    "")
        centre     = request.args.get("centre",     "")
        maladie    = request.args.get("maladie",    "")
        genre      = request.args.get("genre",      "")
        antecedent = request.args.get("antecedent", "")

        conds, params = [], {}
        if date_deb:   conds.append("t.date_diagnostic >= :deb");  params["deb"]   = date_deb
        if date_fin:   conds.append("t.date_diagnostic <= :fin");  params["fin"]   = date_fin
        if annee:      conds.append("t.annee = :annee");            params["annee"] = annee
        if centre:     conds.append("c.nom_centre ILIKE :centre"); params["centre"] = f"%{centre}%"
        if maladie:    conds.append("m.site_maladie ILIKE :mal");  params["mal"]   = f"%{maladie}%"
        if commune:    conds.append("l.commune ILIKE :commune");   params["commune"] = f"%{commune}%"
        if genre:      conds.append("p.genre = :genre");            params["genre"] = genre
        if antecedent: conds.append("a.type_antecedent ILIKE :ant");params["ant"]  = f"%{antecedent}%"

        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        rows = db.session.execute(text(f"""
            SELECT t.date_diagnostic::text AS date,
                   l.commune, c.nom_centre AS centre,
                   m.site_maladie AS type_tb,
                   p.genre, p.tranche_age,
                   a.type_antecedent AS antecedent
            FROM fait_cas_tb f
            JOIN dim_temps        t ON f.id_temps      = t.id_temps
            JOIN dim_centre_sante c ON f.id_centre     = c.id_centre
            JOIN dim_maladie      m ON f.id_maladie    = m.id_maladie
            JOIN dim_patient      p ON f.id_patient    = p.id_patient
            JOIN dim_antecedents  a ON f.id_antecedent = a.id_antecedent
            JOIN dim_lieu         l ON f.id_lieu       = l.id_lieu
            {where}
            ORDER BY t.date_diagnostic DESC
            LIMIT 500
        """), params).mappings().all()

        filtres_info = []
        if annee:      filtres_info.append(f"Année : {annee}")
        if date_deb:   filtres_info.append(f"Du : {date_deb}")
        if date_fin:   filtres_info.append(f"Au : {date_fin}")
        if commune:    filtres_info.append(f"Commune : {commune}")
        if centre:     filtres_info.append(f"Centre : {centre}")
        if maladie:    filtres_info.append(f"Type TB : {maladie}")
        if genre:      filtres_info.append(f"Genre : {genre}")
        if antecedent: filtres_info.append(f"Antécédent : {antecedent}")
        if not filtres_info: filtres_info = ["Aucun filtre — toutes les données"]

        buf    = io.BytesIO()
        doc    = SimpleDocTemplate(buf, pagesize=landscape(A4),
                                   rightMargin=1*cm, leftMargin=1*cm,
                                   topMargin=1.5*cm, bottomMargin=1*cm)
        styles = getSampleStyleSheet()
        NAVY_C = colors.HexColor("#1A3C6E")
        TEAL_C = colors.HexColor("#329D9C")
        LITE_C = colors.HexColor("#EEF8F2")

        elems = []

        # Titre
        title_style = ParagraphStyle("title", parent=styles["Heading1"],
                                     textColor=NAVY_C, fontSize=14, leading=18, spaceAfter=4)
        elems.append(Paragraph("SENTIO — Données TB Tanger — Qualité des données", title_style))

        # Filtres
        filtre_style = ParagraphStyle("filtre", parent=styles["Normal"],
                                      textColor=TEAL_C, fontSize=9, spaceAfter=4)
        elems.append(Paragraph("Filtres appliqués : " + " | ".join(filtres_info), filtre_style))

        # Nb résultats
        info_style = ParagraphStyle("info", parent=styles["Normal"],
                                    textColor=colors.HexColor("#4A6070"), fontSize=9, spaceAfter=10)
        elems.append(Paragraph(f"Total : {len(rows)} enregistrements", info_style))

        # Tableau
        table_data = [["Date", "Commune", "Centre de santé", "Type TB", "Genre", "Tranche d'âge", "Antécédent"]]
        for r in rows:
            centre_short = str(r["centre"] or "—")
            if len(centre_short) > 25: centre_short = centre_short[:23] + "…"
            table_data.append([
                str(r["date"] or "—"),
                str(r["commune"] or "—"),
                centre_short,
                str(r["type_tb"] or "—"),
                str(r["genre"] or "—"),
                str(r["tranche_age"] or "—"),
                str(r["antecedent"] or "—"),
            ])

        col_widths = [2.5*cm, 3.5*cm, 5*cm, 4*cm, 2.2*cm, 2.8*cm, 4.5*cm]
        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            # En-tête
            ("BACKGROUND",    (0,0), (-1,0), NAVY_C),
            ("TEXTCOLOR",     (0,0), (-1,0), colors.white),
            ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE",      (0,0), (-1,0), 8),
            ("ALIGN",         (0,0), (-1,0), "CENTER"),
            # Données
            ("FONTSIZE",      (0,1), (-1,-1), 7.5),
            ("ROWBACKGROUNDS",(0,1), (-1,-1), [colors.white, LITE_C]),
            ("GRID",          (0,0), (-1,-1), 0.4, colors.HexColor("#D0E8E4")),
            ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
            ("TOPPADDING",    (0,0), (-1,-1), 4),
            ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ]))
        elems.append(t)

        doc.build(elems)
        buf.seek(0)

        filename = f"qualite_TB_{date_deb or 'tout'}_{date_fin or 'tout'}.pdf"
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=True, download_name=filename)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Upload fichier Excel + lancer ETL ────────────────────────────────────────
@qualite_bp.post("/upload-etl")
@jwt_required()
def upload_et_etl():
    claims = get_jwt()
    if claims.get("role") != "admin":
        return jsonify({"error": "Accès réservé aux administrateurs"}), 403

    if "fichier" not in request.files:
        return jsonify({"error": "Aucun fichier fourni (champ : 'fichier')"}), 400

    f = request.files["fichier"]
    if not f.filename:
        return jsonify({"error": "Nom de fichier vide"}), 400

    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in {"xlsx", "xls"}:
        return jsonify({"error": "Format non supporté — .xlsx ou .xls requis"}), 400

    upload_dir = os.path.normpath(os.path.join(current_app.root_path, "..", "data"))
    os.makedirs(upload_dir, exist_ok=True)

    filename = secure_filename(f.filename)
    filepath = os.path.join(upload_dir, filename)
    f.save(filepath)

    etl_script = os.path.normpath(os.path.join(current_app.root_path, "..", "etl", "pipelineETL.py"))
    try:
        result = subprocess.run(
            [sys.executable, etl_script, filepath],
            capture_output=True, text=True, timeout=300,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
        )
        if result.returncode == 0:
            vider_cache_modeles()  # données changées → forcer le ré-entraînement au prochain appel
            try:
                coords_script = os.path.normpath(
                    os.path.join(current_app.root_path, "..", "etl", "update_coords.py")
                )
                if os.path.exists(coords_script):
                    subprocess.run(
                        [sys.executable, coords_script],
                        capture_output=True, text=True, timeout=30,
                        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
                    )
            except Exception:
                pass

        return jsonify({
            "status":  "success" if result.returncode == 0 else "error",
            "fichier": filename,
            "stdout":  result.stdout[-3000:],
            "stderr":  result.stderr[-1000:] if result.stderr else "",
        }), 200
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Timeout — l'ETL a dépassé 5 minutes"}), 504
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Lancer l'ETL ──────────────────────────────────────────────────────────────
@qualite_bp.post("/etl/lancer")
@jwt_required()
def lancer_etl():
    claims = get_jwt()
    if claims.get("role") != "admin":
        return jsonify({"error": "Accès réservé aux administrateurs"}), 403

    fichier = os.path.join(current_app.root_path, "..", "data",
                           "donnees_tb.xlsx")
    fichier = os.path.normpath(fichier)

    if not os.path.exists(fichier):
        return jsonify({"error": f"Fichier introuvable : {fichier}"}), 404

    try:
        etl_script = os.path.join(current_app.root_path, "..", "etl", "pipelineETL.py")
        result = subprocess.run(
            [sys.executable, etl_script, fichier],
            capture_output=True, text=True, timeout=300,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        )

        # Après ETL réussi → restaurer les coordonnées GPS
        if result.returncode == 0:
            vider_cache_modeles()  # données changées → forcer le ré-entraînement au prochain appel
            try:
                coords_script = os.path.join(current_app.root_path, "..", "etl", "update_coords.py")
                coords_script = os.path.normpath(coords_script)
                if os.path.exists(coords_script):
                    subprocess.run(
                        [sys.executable, coords_script],
                        capture_output=True, text=True, timeout=30,
                        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
                    )
            except Exception:
                pass

        return jsonify({
            "status":  "success" if result.returncode == 0 else "error",
            "stdout":  result.stdout[-3000:],
            "stderr":  result.stderr[-1000:] if result.stderr else "",
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Liste des centres et maladies pour filtres ────────────────────────────────
@qualite_bp.get("/filtres")
@jwt_required()
def filtres():
    centres  = db.session.execute(text("SELECT DISTINCT nom_centre FROM dim_centre_sante ORDER BY nom_centre")).mappings().all()
    maladies = db.session.execute(text("SELECT DISTINCT site_maladie FROM dim_maladie ORDER BY site_maladie")).mappings().all()
    return jsonify({
        "centres":  [r["nom_centre"]   for r in centres],
        "maladies": [r["site_maladie"] for r in maladies],
    }), 200
