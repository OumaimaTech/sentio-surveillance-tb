# Sentio

**Surveillez. Prédisez. Protégez.**

La tuberculose se soigne, à condition de repérer à temps les endroits et les moments où elle progresse. Sentio transforme un fichier Excel de cas en une plateforme de surveillance : une carte, des alertes et des prévisions, pensées pour les équipes de santé de Tanger-Assilah.

![Page d'accueil de Sentio](docs/accueil.png)

> 🔒 **Aucune donnée de patient dans ce dépôt.** Les données de santé du projet sont confidentielles. Les cas, les centres de santé et les captures présentés ici sont entièrement fictifs.

## Trois questions, une plateforme

### Où agir ?
La carte montre les cas par commune et la distance jusqu'au centre de référence.

![Carte des cas, données fictives](docs/map.png)

### Que se passe-t-il d'inhabituel ?
Trois méthodes (Isolation Forest, Z-score et CUSUM) repèrent les mois qui s'écartent de la normale.

![Mois inhabituels, données fictives](docs/anomalies.png)

### À quoi se préparer ?
Trois modèles (Prophet, SARIMA et XGBoost) estiment les cas des 12 prochains mois, avec leur marge d'incertitude.

![Prévision des cas, données fictives](docs/predictions.png)

## Aussi dans Sentio

- Tableau de bord par année, âge, sexe et commune
- Import de fichiers Excel et contrôle de la qualité des données
- Rapports exportables en PDF et en Excel
- Comptes administrateur et docteur, avec authentification JWT

![Tableau de bord, données fictives](docs/dashboard.png)

## Technologies

Python, Flask, SQLAlchemy, PostgreSQL (schéma en étoile), pandas, scikit-learn, Prophet, statsmodels, XGBoost, JavaScript, D3.js, Docker

## Lancer la démonstration

1. Copier `.env.example` en `.env` et remplacer toutes les valeurs.
2. Démarrer la base et l'application :

   ```bash
   docker compose up -d --build
   ```

3. Générer des données fictives et les charger :

   ```bash
   docker compose exec web python etl/generer_donnees_demo.py
   docker compose exec web python etl/pipelineETL.py
   docker compose exec web python etl/update_coords.py
   docker compose restart web
   ```

4. Créer un compte administrateur :

   ```bash
   docker compose exec web python etl/creer_admin.py
   ```

5. Ouvrir <http://localhost:5000>.

## Structure

```
app/        Application Flask : routes, modèles, services et pages
database/   Création des tables PostgreSQL
etl/        Import Excel, coordonnées et données fictives
```

Les limites administratives de la carte viennent de [GADM](https://gadm.org).

## Équipe

- **Oumaima Ettalhi**
- **Souhaila Benaouate**

Projet académique. Sentio n'est pas un dispositif médical : ses résultats ne remplacent pas l'avis des professionnels de santé.
