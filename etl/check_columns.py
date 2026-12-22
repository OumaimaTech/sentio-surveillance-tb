import pandas as pd
import sys

fichier = sys.argv[1]
df = pd.read_excel(fichier, sheet_name=None)

for nom_feuille, feuille in df.items():
    print(f"\n=== Feuille : {nom_feuille} ===")
    for i, col in enumerate(feuille.columns):
        print(f"  {i+1}. '{col}'")
    break  # afficher seulement la première feuille
