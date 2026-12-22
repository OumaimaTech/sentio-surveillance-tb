
from .database import db


class DimPatient(db.Model):
    __tablename__ = "dim_patient"

    id_patient = db.Column(db.Integer, primary_key=True, autoincrement=True)
    genre = db.Column(db.String(10), nullable=False)          # Masculin / Féminin
    date_naissance = db.Column(db.Date, nullable=True)
    age = db.Column(db.Integer, nullable=True)
    tranche_age = db.Column(db.String(20), nullable=True)     # 0-14, 15-24, 25-44, 45-64, 65+

    cas = db.relationship("FaitCasTB", back_populates="patient")

    def __repr__(self):
        return f"<DimPatient {self.id_patient} {self.genre} {self.tranche_age}>"


class DimTemps(db.Model):
    __tablename__ = "dim_temps"

    id_temps = db.Column(db.Integer, primary_key=True, autoincrement=True)
    date_diagnostic = db.Column(db.Date, nullable=False, unique=True)
    annee = db.Column(db.Integer, nullable=False)
    mois = db.Column(db.Integer, nullable=False)             # 1-12
    nom_mois = db.Column(db.String(15), nullable=False)      # Janvier, Février…
    trimestre = db.Column(db.Integer, nullable=False)        # 1-4
    semaine = db.Column(db.Integer, nullable=False)          # numéro de semaine ISO
    jour_semaine = db.Column(db.String(12), nullable=True)   # Lundi, Mardi…

    cas = db.relationship("FaitCasTB", back_populates="temps")

    def __repr__(self):
        return f"<DimTemps {self.date_diagnostic}>"


class DimLieu(db.Model):
    __tablename__ = "dim_lieu"

    id_lieu = db.Column(db.Integer, primary_key=True, autoincrement=True)
    commune = db.Column(db.String(100), nullable=False, unique=True)
    latitude = db.Column(db.Numeric(10, 6), nullable=True)
    longitude = db.Column(db.Numeric(10, 6), nullable=True)
    zone_urbaine = db.Column(db.Boolean, nullable=True)      # True=urbaine, False=rurale

    cas = db.relationship("FaitCasTB", back_populates="lieu")

    def __repr__(self):
        return f"<DimLieu {self.commune}>"


class DimCentreSante(db.Model):
    __tablename__ = "dim_centre_sante"

    id_centre = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nom_centre = db.Column(db.String(150), nullable=False)
    type_centre = db.Column(db.String(10), nullable=False)   # CSU-1, CSU-2, CSR-1

    cas = db.relationship("FaitCasTB", back_populates="centre")

    def __repr__(self):
        return f"<DimCentreSante {self.nom_centre} ({self.type_centre})>"


class DimMaladie(db.Model):
    __tablename__ = "dim_maladie"

    id_maladie = db.Column(db.Integer, primary_key=True, autoincrement=True)
    site_maladie = db.Column(db.String(50), nullable=False)          # Pulmonaire / Extra-pulmonaire / Mixte
    type_tb_pulmonaire = db.Column(db.String(100), nullable=True)    # TB CS - Type de tuberculose pulmonaire
    site_extra_pulmonaire = db.Column(db.String(100), nullable=True) # TB CS - Site extra pulmonaire
    tep_multifocale = db.Column(db.String(10), nullable=True)        # TB CS - TEP multifocale (Oui/Non)

    cas = db.relationship("FaitCasTB", back_populates="maladie")

    def __repr__(self):
        return f"<DimMaladie {self.site_maladie}>"


class DimAntecedents(db.Model):
    __tablename__ = "dim_antecedents"

    id_antecedent = db.Column(db.Integer, primary_key=True, autoincrement=True)
    # Nouveau / Rechute / Traitement après perte de vue / Traitement après échec / Inconnu
    type_antecedent = db.Column(db.String(60), nullable=False, unique=True)

    cas = db.relationship("FaitCasTB", back_populates="antecedent")

    def __repr__(self):
        return f"<DimAntecedents {self.type_antecedent}>"
