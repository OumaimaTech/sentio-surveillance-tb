"""
Modèle KpiHistorique — enregistre un instantané (snapshot) des KPI à chaque
fois qu'un filtre est appliqué sur le tableau de bord.

Table : kpi_historique

Permet de garder une trace de ce qui a été consulté : quel filtre (année ou
plage de dates) et quelles valeurs clés étaient affichées à ce moment-là.
"""
from datetime import datetime
from .database import db


class KpiHistorique(db.Model):
    __tablename__ = "kpi_historique"

    id            = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # Filtre appliqué au moment de la consultation
    annee         = db.Column(db.Integer,  nullable=True)   # None = toutes les années
    date_debut    = db.Column(db.String(10), nullable=True) # YYYY-MM-DD
    date_fin      = db.Column(db.String(10), nullable=True)

    # Valeurs clés affichées (snapshot)
    total_cas     = db.Column(db.Integer, nullable=True)
    nb_communes   = db.Column(db.Integer, nullable=True)
    nb_centres    = db.Column(db.Integer, nullable=True)
    pct_masculin  = db.Column(db.Float,   nullable=True)

    # Audit
    consulte_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id":           self.id,
            "annee":        self.annee,
            "date_debut":   self.date_debut,
            "date_fin":     self.date_fin,
            "total_cas":    self.total_cas,
            "nb_communes":  self.nb_communes,
            "nb_centres":   self.nb_centres,
            "pct_masculin": self.pct_masculin,
            "consulte_at":  self.consulte_at.isoformat() if self.consulte_at else None,
        }

    def __repr__(self):
        return f"<KpiHistorique annee={self.annee} total={self.total_cas}>"
