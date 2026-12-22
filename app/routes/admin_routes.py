from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt
from ..models.database import db
from ..models.user import User
from datetime import datetime

admin_bp = Blueprint("admin", __name__)


def require_admin():
    claims = get_jwt()
    if claims.get("role") != "admin":
        return jsonify({"error": "Accès réservé aux administrateurs"}), 403
    return None


# ── Liste des utilisateurs ────────────────────────────────────────────────────
@admin_bp.get("/users")
@jwt_required()
def list_users():
    err = require_admin()
    if err: return err
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify([u.to_dict() for u in users]), 200


# ── Comptes en attente de validation ─────────────────────────────────────────
@admin_bp.get("/users/en-attente")
@jwt_required()
def users_en_attente():
    err = require_admin()
    if err: return err
    users = User.query.filter_by(en_attente=True).order_by(User.created_at.desc()).all()
    return jsonify([u.to_dict() for u in users]), 200


# ── Valider (approuver) un compte ─────────────────────────────────────────────
@admin_bp.patch("/users/<int:uid>/valider")
@jwt_required()
def valider_user(uid):
    err = require_admin()
    if err: return err
    u = User.query.get_or_404(uid)
    u.actif      = True
    u.en_attente = False
    db.session.commit()
    return jsonify({"message": f"Compte {u.username} validé", "user": u.to_dict()}), 200


# ── Rejeter (supprimer) un compte en attente ──────────────────────────────────
@admin_bp.delete("/users/<int:uid>/rejeter")
@jwt_required()
def rejeter_user(uid):
    err = require_admin()
    if err: return err
    u = User.query.get_or_404(uid)
    if not u.en_attente:
        return jsonify({"error": "Ce compte n'est pas en attente"}), 400
    db.session.delete(u)
    db.session.commit()
    return jsonify({"message": f"Compte {u.username} rejeté et supprimé"}), 200


# ── Activer / désactiver un utilisateur ──────────────────────────────────────
@admin_bp.patch("/users/<int:uid>/toggle")
@jwt_required()
def toggle_user(uid):
    err = require_admin()
    if err: return err
    u = User.query.get_or_404(uid)
    u.actif = not u.actif
    # Activer ou désactiver tranche le statut : le compte n'est plus « en attente ».
    u.en_attente = False
    db.session.commit()
    return jsonify({"id": u.id, "actif": u.actif, "en_attente": u.en_attente}), 200


# ── Changer le rôle d'un utilisateur ─────────────────────────────────────────
@admin_bp.patch("/users/<int:uid>/role")
@jwt_required()
def change_role(uid):
    err = require_admin()
    if err: return err
    data = request.get_json() or {}
    role = data.get("role", "")
    if role not in {"admin", "docteur"}:
        return jsonify({"error": "Rôle invalide (admin ou docteur)"}), 400
    u = User.query.get_or_404(uid)
    u.role = role
    db.session.commit()
    return jsonify({"id": u.id, "role": u.role}), 200


# ── Alertes / notifications ───────────────────────────────────────────────────
# Stockage en mémoire (sera remplacé par DB en Phase 5)
_notifications = []

@admin_bp.get("/notifications")
@jwt_required()
def get_notifications():
    return jsonify(_notifications[-50:]), 200


@admin_bp.post("/notifications")
@jwt_required()
def create_notification():
    err = require_admin()
    if err: return err
    data = request.get_json() or {}
    notif = {
        "id":      len(_notifications) + 1,
        "titre":   data.get("titre", ""),
        "message": data.get("message", ""),
        "niveau":  data.get("niveau", "info"),   # info / vigilance / critique
        "date":    datetime.utcnow().isoformat(),
        "lu":      False,
    }
    _notifications.append(notif)
    return jsonify(notif), 201


@admin_bp.patch("/notifications/<int:nid>/lu")
@jwt_required()
def marquer_lu(nid):
    for n in _notifications:
        if n["id"] == nid:
            n["lu"] = True
            return jsonify(n), 200
    return jsonify({"error": "Notification introuvable"}), 404


# ── Statistiques admin ────────────────────────────────────────────────────────
@admin_bp.get("/stats")
@jwt_required()
def admin_stats():
    err = require_admin()
    if err: return err
    total = User.query.count()
    actifs = User.query.filter_by(actif=True).count()
    notifs_non_lues = sum(1 for n in _notifications if not n["lu"])
    en_attente = User.query.filter_by(en_attente=True).count()
    return jsonify({
        "total_users":            total,
        "users_actifs":           actifs,
        "users_en_attente":       en_attente,
        "notifications_non_lues": notifs_non_lues,
    }), 200
