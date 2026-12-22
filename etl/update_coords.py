"""Met à jour les coordonnées GPS et la zone (urbaine ou rurale) dans dim_lieu."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text

from app import create_app
from app.models.database import db
from referentiel_centres import COMMUNES_URBAINES, COORDS_COMMUNES

with create_app().app_context():
    rows = db.session.execute(text("SELECT id_lieu, commune FROM dim_lieu")).mappings().all()
    absentes = []
    for row in rows:
        coords = COORDS_COMMUNES.get(row["commune"])
        if not coords:
            absentes.append(row["commune"])
            continue
        db.session.execute(text("""
            UPDATE dim_lieu
            SET latitude = :lat, longitude = :lon, zone_urbaine = :urb
            WHERE id_lieu = :id
        """), {"lat": coords[0], "lon": coords[1],
               "urb": row["commune"] in COMMUNES_URBAINES, "id": row["id_lieu"]})
    db.session.commit()
    print(f"Coordonnées mises à jour : {len(rows) - len(absentes)} communes")
    if absentes:
        print(f"Non trouvées ({len(absentes)}) : {absentes}")
