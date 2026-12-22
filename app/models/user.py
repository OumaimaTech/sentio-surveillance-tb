from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from .database import db


class User(db.Model):
    __tablename__ = "users"

    id            = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username      = db.Column(db.String(80),  unique=True, nullable=False)
    email         = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nom_complet   = db.Column(db.String(120), nullable=True)

    # admin / docteur (seuls rôles autorisés)
    role          = db.Column(db.String(20), nullable=False, default="docteur")

    # actif = compte activé par admin | en_attente = inscription non encore validée
    actif         = db.Column(db.Boolean, default=True)
    en_attente    = db.Column(db.Boolean, default=False)   # True = attend validation admin

    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    last_login    = db.Column(db.DateTime, nullable=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id":          self.id,
            "username":    self.username,
            "email":       self.email,
            "nom_complet": self.nom_complet,
            "role":        self.role,
            "actif":       self.actif,
            "en_attente":  self.en_attente,
            "created_at":  self.created_at.isoformat() if self.created_at else None,
            "last_login":  self.last_login.isoformat()  if self.last_login  else None,
        }

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"
