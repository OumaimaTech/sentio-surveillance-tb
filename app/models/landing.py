from datetime import datetime
from .database import db


class ContactMessage(db.Model):
    """Message envoyé depuis le formulaire de contact de la landing page."""
    __tablename__ = "contact_messages"

    id         = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nom        = db.Column(db.String(120), nullable=False)
    email      = db.Column(db.String(120), nullable=False)
    sujet      = db.Column(db.String(200), nullable=True)
    message    = db.Column(db.Text, nullable=False)
    traite     = db.Column(db.Boolean, default=False)   # marqué traité par un admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id":         self.id,
            "nom":        self.nom,
            "email":      self.email,
            "sujet":      self.sujet,
            "message":    self.message,
            "traite":     self.traite,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self):
        return f"<ContactMessage {self.email}>"
