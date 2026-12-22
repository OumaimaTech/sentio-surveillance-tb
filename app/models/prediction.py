"""
Modèle Prediction — persistance des prévisions ML.
Table : prediction
Stocke les prévisions générées par les modèles ML.
"""
from datetime import datetime, date
from .database import db


class Prediction(db.Model):
    __tablename__ = "prediction"

    id               = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # Modèle utilisé
    modele_utilise   = db.Column(db.String(50), nullable=False)   # prophet / sarima / xgboost

    # Filtres d'entraînement
    annees_train     = db.Column(db.String(20), nullable=True)    # "2023,2024,2025"
    site_maladie     = db.Column(db.String(60), nullable=True)    # filtre type TB (None = tous)

    # Horizon
    horizon_mois     = db.Column(db.Integer, nullable=False)      # 3 / 6 / 12

    # Métriques d'évaluation
    rmse             = db.Column(db.Float, nullable=True)
    mae              = db.Column(db.Float, nullable=True)
    mape             = db.Column(db.Float, nullable=True)
    r2               = db.Column(db.Float, nullable=True)
    aic              = db.Column(db.Float, nullable=True)         # SARIMA uniquement

    # Première valeur prévue (résumé)
    premiere_prevision    = db.Column(db.Float,  nullable=True)
    mois_pic_prevu        = db.Column(db.String(7), nullable=True)  # YYYY-MM
    valeur_pic_prevue     = db.Column(db.Integer, nullable=True)

    # Audit
    genere_at        = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id":                  self.id,
            "modele_utilise":      self.modele_utilise,
            "annees_train":        self.annees_train,
            "site_maladie":        self.site_maladie,
            "horizon_mois":        self.horizon_mois,
            "rmse":                self.rmse,
            "mae":                 self.mae,
            "mape":                self.mape,
            "r2":                  self.r2,
            "aic":                 self.aic,
            "mois_pic_prevu":      self.mois_pic_prevu,
            "valeur_pic_prevue":   self.valeur_pic_prevue,
            "genere_at":           self.genere_at.isoformat() if self.genere_at else None,
        }

    def __repr__(self):
        return f"<Prediction {self.modele_utilise} h={self.horizon_mois} rmse={self.rmse}>"
