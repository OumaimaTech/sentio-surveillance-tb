"""
Référentiel FICTIF des centres de santé utilisé par la démonstration.

Les noms et les positions sont inventés. Pour un déploiement réel, remplacer ce
fichier par le référentiel officiel, sans le publier.
"""

# nom du centre : (commune, latitude, longitude)
CENTRES = {
    "Centre Démo 01": ("Tanger-Médina", 35.774, -5.822),
    "Centre Démo 02": ("Charf-Mghogha", 35.768, -5.775),
    "Centre Démo 03": ("Charf-Souani", 35.752, -5.808),
    "Centre Démo 04": ("Béni Makada", 35.745, -5.835),
    "Centre Démo 05": ("Gzenaya", 35.705, -5.905),
    "Centre Démo 06": ("Aouama", 35.700, -5.830),
    "Centre Démo 07": ("Hjar Nhal", 35.640, -5.870),
    "Centre Démo 08": ("Aquouass Briech", 35.590, -5.965),
    "Centre Démo 09": ("Dar Chaoui", 35.560, -5.780),
    "Centre Démo 10": ("Had Al Gharbia", 35.515, -5.945),
    "Centre Démo 11": ("Sidi Yamani", 35.400, -5.975),
    "Centre Démo 12": ("Assilah", 35.465, -6.020),
}

COMMUNES_URBAINES = {
    "Tanger-Médina", "Charf-Mghogha", "Charf-Souani", "Béni Makada", "Assilah",
}

# Coordonnées par centre et par commune
COORDS_CENTRES = {nom: (lat, lon) for nom, (_, lat, lon) in CENTRES.items()}
COORDS_COMMUNES = {commune: (lat, lon) for commune, lat, lon in CENTRES.values()}
