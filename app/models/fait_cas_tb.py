from .database import db


class FaitCasTB(db.Model):
    __tablename__ = "fait_cas_tb"

    id_cas = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # Clés étrangères vers les dimensions
    id_patient = db.Column(db.Integer, db.ForeignKey("dim_patient.id_patient"), nullable=False)
    id_temps = db.Column(db.Integer, db.ForeignKey("dim_temps.id_temps"), nullable=False)
    id_lieu = db.Column(db.Integer, db.ForeignKey("dim_lieu.id_lieu"), nullable=False)
    id_centre = db.Column(db.Integer, db.ForeignKey("dim_centre_sante.id_centre"), nullable=False)
    id_maladie = db.Column(db.Integer, db.ForeignKey("dim_maladie.id_maladie"), nullable=False)
    id_antecedent = db.Column(db.Integer, db.ForeignKey("dim_antecedents.id_antecedent"), nullable=False)

    # Mesures
    annee_source = db.Column(db.Integer, nullable=False)   # 2023 / 2024 / 2025

    # Relations
    patient = db.relationship("DimPatient", back_populates="cas")
    temps = db.relationship("DimTemps", back_populates="cas")
    lieu = db.relationship("DimLieu", back_populates="cas")
    centre = db.relationship("DimCentreSante", back_populates="cas")
    maladie = db.relationship("DimMaladie", back_populates="cas")
    antecedent = db.relationship("DimAntecedents", back_populates="cas")

    def __repr__(self):
        return f"<FaitCasTB id={self.id_cas} annee={self.annee_source}>"
