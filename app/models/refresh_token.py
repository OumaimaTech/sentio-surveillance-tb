"""
Modèle RefreshToken — gestion des tokens de rafraîchissement.
Table : refresh_token
Stocke les refresh tokens pour validation et révocation.
"""
from datetime import datetime
from .database import db


class RefreshToken(db.Model):
    __tablename__ = "refresh_token"

    id             = db.Column(db.Integer, primary_key=True, autoincrement=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    token_hash     = db.Column(db.String(512), nullable=False, unique=True)
    expires_at     = db.Column(db.DateTime, nullable=False)
    revoked        = db.Column(db.Boolean, default=False)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)

    utilisateur    = db.relationship("User", backref="refresh_tokens")

    def is_valid(self):
        return not self.revoked and self.expires_at > datetime.utcnow()

    def to_dict(self):
        return {
            "id":             self.id,
            "utilisateur_id": self.utilisateur_id,
            "expires_at":     self.expires_at.isoformat(),
            "revoked":        self.revoked,
            "created_at":     self.created_at.isoformat(),
        }

    def __repr__(self):
        return f"<RefreshToken user={self.utilisateur_id} revoked={self.revoked}>"
