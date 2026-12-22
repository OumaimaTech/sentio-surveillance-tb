"""Crée un compte administrateur. Le mot de passe est demandé, jamais affiché."""

import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import create_app
from app.models.database import db
from app.models.user import User


def main():
    username = input("Nom d'utilisateur : ").strip()
    email = input("Email : ").strip()
    mot_de_passe = getpass.getpass("Mot de passe (8 caractères minimum) : ")
    if not username or not email or len(mot_de_passe) < 8:
        sys.exit("Nom, email et mot de passe de 8 caractères minimum obligatoires.")

    with create_app().app_context():
        if User.query.filter((User.username == username) | (User.email == email)).first():
            sys.exit("Ce nom d'utilisateur ou cet email existe déjà.")
        admin = User(username=username, email=email, role="admin", actif=True, en_attente=False)
        admin.set_password(mot_de_passe)
        db.session.add(admin)
        db.session.commit()
    print(f"Compte administrateur « {username} » créé.")


if __name__ == "__main__":
    main()
