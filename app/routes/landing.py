import re
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt
from ..models.database import db
from ..models.landing import ContactMessage

landing_bp = Blueprint("landing", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email_valide(email: str) -> bool:
    return bool(EMAIL_RE.match(email or ""))


def _require_admin():
    if get_jwt().get("role") != "admin":
        return jsonify({"error": "Accès réservé aux administrateurs"}), 403
    return None


# ── Formulaire de contact (public) ────────────────────────────────────────────
@landing_bp.post("/contact")
def contact():
    data    = request.get_json(silent=True) or {}
    nom     = (data.get("nom")     or "").strip()
    email   = (data.get("email")   or "").strip().lower()
    sujet   = (data.get("sujet")   or "").strip()
    message = (data.get("message") or "").strip()

    if not nom or not email or not message:
        return jsonify({"error": "Nom, email et message sont requis"}), 400
    if not _email_valide(email):
        return jsonify({"error": "Adresse email invalide"}), 400
    if len(message) > 5000:
        return jsonify({"error": "Message trop long (5000 caractères max)"}), 400

    msg = ContactMessage(nom=nom, email=email, sujet=sujet or None, message=message)
    db.session.add(msg)
    db.session.commit()
    return jsonify({"message": "Votre message a bien été envoyé. Merci !"}), 201


# ── Consultation (admin uniquement) ───────────────────────────────────────────
@landing_bp.get("/contact/messages")
@jwt_required()
def list_messages():
    err = _require_admin()
    if err:
        return err
    msgs = ContactMessage.query.order_by(ContactMessage.created_at.desc()).all()
    return jsonify([m.to_dict() for m in msgs]), 200


@landing_bp.patch("/contact/messages/<int:msg_id>/traite")
@jwt_required()
def marquer_traite(msg_id):
    err = _require_admin()
    if err:
        return err
    msg = ContactMessage.query.get(msg_id)
    if not msg:
        return jsonify({"error": "Message introuvable"}), 404
    msg.traite = True
    db.session.commit()
    return jsonify({"message": "Message marqué comme traité"}), 200
