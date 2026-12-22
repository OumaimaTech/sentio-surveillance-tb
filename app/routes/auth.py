from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity, get_jwt,
    set_access_cookies, set_refresh_cookies, unset_jwt_cookies,
)
from datetime import datetime, timedelta
import hashlib
from ..models.database import db
from ..models.user import User
from ..models.refresh_token import RefreshToken

auth_bp = Blueprint("auth", __name__)

EMAIL_DOMAIN = "@sentio.ma"


def _valider_email(email: str) -> str | None:
    """Retourne message d'erreur ou None si OK."""
    if not email:
        return "Email requis"
    if not email.endswith(EMAIL_DOMAIN):
        return f"L'email doit être au format prenom.nom{EMAIL_DOMAIN}"
    return None


# ── Inscription (médecins uniquement — validation admin requise) ───────────────
@auth_bp.post("/register")
def register():
    data       = request.get_json(silent=True) or {}
    username   = (data.get("username")   or "").strip()
    email      = (data.get("email")      or "").strip().lower()
    password   = data.get("password", "")
    nom_complet= (data.get("nom_complet") or "").strip()

    # Validations
    if not username or not email or not password:
        return jsonify({"error": "username, email et password sont requis"}), 400

    err_email = _valider_email(email)
    if err_email:
        return jsonify({"error": err_email}), 400

    if len(password) < 6:
        return jsonify({"error": "Le mot de passe doit contenir au moins 6 caractères"}), 400

    # Seul le rôle docteur peut s'inscrire — l'admin est créé manuellement
    role = "docteur"

    if User.query.filter(
        (User.username == username) | (User.email == email)
    ).first():
        return jsonify({"error": "Nom d'utilisateur ou email déjà utilisé"}), 409

    user = User(
        username=username,
        email=email,
        nom_complet=nom_complet,
        role=role,
        actif=False,       # inactif jusqu'à validation admin
        en_attente=True,   # marqué comme en attente
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return jsonify({
        "message": "Compte créé — en attente de validation par l'administrateur",
        "en_attente": True,
    }), 201


# ── Connexion ──────────────────────────────────────────────────────────────────
@auth_bp.post("/login")
def login():
    try:
        data       = request.get_json(silent=True) or {}
        identifier = (data.get("username") or "").strip()
        password   = data.get("password", "")

        if not identifier or not password:
            return jsonify({"error": "Identifiants invalides"}), 401

        # Accepter username OU email
        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier)
        ).first()

        if not user or not user.check_password(password):
            return jsonify({"error": "Identifiants invalides"}), 401

        # actif = source de vérité. Un compte actif est validé, même si un ancien
        # drapeau en_attente est resté à True (cas réactivation via le toggle admin).
        if not user.actif:
            if user.en_attente:
                return jsonify({"error": "Votre compte est en attente de validation par l'administrateur"}), 403
            return jsonify({"error": "Votre compte a été désactivé — contactez l'administrateur"}), 403

        access_token  = create_access_token(
            identity=str(user.id),
            additional_claims={"role": user.role, "username": user.username},
        )
        refresh_token = create_refresh_token(identity=str(user.id))

        # ── Mise à jour last_login + sauvegarde refresh token ─────────────────
        # Wrappé dans try/except : fonctionne même si la migration SQL
        # database/03_nouvelles_tables_uml.sql n'a pas encore été exécutée.
        try:
            user.last_login = datetime.utcnow()
            token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
            rt = RefreshToken(
                utilisateur_id=user.id,
                token_hash=token_hash,
                expires_at=datetime.utcnow() + timedelta(days=7),
            )
            db.session.add(rt)
            db.session.commit()
        except Exception:
            db.session.rollback()   # table manquante → rollback silencieux, login continue

        last_login_str = user.last_login.isoformat() if user.last_login else None

        resp = jsonify({
            "access_token":  access_token,
            "refresh_token": refresh_token,
            "user": {
                "id":          user.id,
                "username":    user.username,
                "email":       user.email,
                "nom_complet": user.nom_complet,
                "role":        user.role,
                "last_login":  last_login_str,
            },
        })
        # Pose aussi les tokens en cookies → protège la navigation directe (pages)
        set_access_cookies(resp, access_token)
        set_refresh_cookies(resp, refresh_token)
        return resp, 200

    except Exception:
        # Toute erreur imprévue (DB injoignable, bug, etc.) → message propre,
        # jamais de trace technique exposée à l'utilisateur.
        db.session.rollback()
        return jsonify({"error": "Une erreur est survenue, veuillez réessayer"}), 500


# ── Déconnexion (efface les cookies JWT) ────────────────────────────────────────
@auth_bp.post("/logout")
def logout():
    resp = jsonify({"message": "Déconnecté"})
    unset_jwt_cookies(resp)
    return resp, 200


# ── Renouvellement du token ────────────────────────────────────────────────────
@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user_id = get_jwt_identity()
    user = User.query.get(int(user_id))
    if not user or not user.actif:
        return jsonify({"error": "Compte inactif"}), 401

    new_token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "username": user.username},
    )
    resp = jsonify({"access_token": new_token})
    set_access_cookies(resp, new_token)
    return resp, 200


# ── Profil courant ─────────────────────────────────────────────────────────────
@auth_bp.get("/me")
@jwt_required()
def me():
    user_id = get_jwt_identity()
    user = User.query.get(int(user_id))
    if not user:
        return jsonify({"error": "Utilisateur introuvable"}), 404
    return jsonify(user.to_dict()), 200


# ── Modifier son propre profil ─────────────────────────────────────────────────
@auth_bp.patch("/me")
@jwt_required()
def update_me():
    user_id = get_jwt_identity()
    user    = User.query.get(int(user_id))
    if not user:
        return jsonify({"error": "Utilisateur introuvable"}), 404

    data = request.get_json(silent=True) or {}

    # Nom complet
    if "nom_complet" in data:
        user.nom_complet = data["nom_complet"].strip()

    # Username
    if "username" in data:
        new_username = data["username"].strip()
        if new_username and new_username != user.username:
            if User.query.filter_by(username=new_username).first():
                return jsonify({"error": "Ce nom d'utilisateur est déjà pris"}), 409
            user.username = new_username

    # Email
    if "email" in data:
        new_email = data["email"].strip().lower()
        if new_email and new_email != user.email:
            err = _valider_email(new_email)
            if err:
                return jsonify({"error": err}), 400
            if User.query.filter_by(email=new_email).first():
                return jsonify({"error": "Cet email est déjà utilisé"}), 409
            user.email = new_email

    # Mot de passe
    if "password" in data and data["password"]:
        if len(data["password"]) < 6:
            return jsonify({"error": "Mot de passe trop court (min 6 caractères)"}), 400
        user.set_password(data["password"])

    db.session.commit()
    return jsonify({"message": "Profil mis à jour", "user": user.to_dict()}), 200
