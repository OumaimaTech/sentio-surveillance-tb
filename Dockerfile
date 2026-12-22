# ── Image de l'application Sentio (Flask + Gunicorn) ──────────────────────────
# On part d'une image Python légère officielle.
FROM python:3.11-slim

# Dépendance système nécessaire à xgboost / scikit-learn (calcul parallèle).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Dossier de travail dans le conteneur.
WORKDIR /app

# 1) On copie d'abord SEULEMENT requirements.txt et on installe les librairies.
#    (Astuce : tant que requirements ne change pas, Docker réutilise ce cache
#     et ne réinstalle pas tout à chaque build.)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Puis on copie le reste du code.
COPY . .

# Port exposé par l'application.
EXPOSE 5000

# Commande de démarrage : Gunicorn (serveur de production), comme l'ancien Procfile.
CMD ["gunicorn", "run:app", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--timeout", "120"]
