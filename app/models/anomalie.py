"""
Modèle Anomalie — persistance des anomalies détectées.
Table : anomalie
"""
from datetime import datetime
from .database import db


class Anomalie(db.Model):
    __tablename__ = "anomalie"

    id               = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # Méthode de détection
    methode          = db.Column(db.String(50), nullable=False)    # isolation-forest / zscore / cusum

    # Période et filtre
    annee            = db.Column(db.Integer,  nullable=True)       # année filtrée (None = toutes)
    site_maladie     = db.Column(db.String(60), nullable=True)     # filtre type TB (None = tous)
    mois_anomalie    = db.Column(db.String(7),  nullable=False)    # YYYY-MM

    # Score et criticité
    nb_cas           = db.Column(db.Integer,  nullable=True)
    score            = db.Column(db.Float,    nullable=True)       # score du détecteur
    niveau_criticite = db.Column(db.String(10), nullable=False, default="vert")
                                                                   # rouge / orange / vert
    # Paramètres utilisés
    contamination    = db.Column(db.Float,  nullable=True)         # pour Isolation Forest
    seuil_z          = db.Column(db.Float,  nullable=True)         # pour Z-score
    cusum_k          = db.Column(db.Float,  nullable=True)         # pour CUSUM
    cusum_h          = db.Column(db.Float,  nullable=True)         # pour CUSUM

    # Workflow
    traitee          = db.Column(db.Boolean, default=False)
    detectee_at      = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id":               self.id,
            "methode":          self.methode,
            "annee":            self.annee,
            "site_maladie":     self.site_maladie,
            "mois_anomalie":    self.mois_anomalie,
            "nb_cas":           self.nb_cas,
            "score":            self.score,
            "niveau_criticite": self.niveau_criticite,
            "traitee":          self.traitee,
            "detectee_at":      self.detectee_at.isoformat() if self.detectee_at else None,
        }

    def __repr__(self):
        return f"<Anomalie {self.mois_anomalie} {self.methode} {self.niveau_criticite}>"
