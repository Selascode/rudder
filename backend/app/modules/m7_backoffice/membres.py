"""Comptes de l'équipe Rudder (DEC-046), gérés en ligne de commande depuis le conteneur
`backoffice` : aucune route ne crée de membre (pas d'auto-inscription au back-office).

    python -m app.modules.m7_backoffice.membres creer --email a@rudder.fr --nom "Alex"
    python -m app.modules.m7_backoffice.membres desactiver --email a@rudder.fr

`creer` demande le mot de passe sans l'afficher, puis affiche UNE fois le secret TOTP et son
URI `otpauth://` (à scanner dans l'application d'authentification) : ils ne sont plus
consultables ensuite. Un membre désactivé perd l'accès à sa requête suivante.
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy.exc import IntegrityError

from app.core.database import backoffice_transaction, dispose_engines
from app.core.security import hash_password
from app.modules.m7_backoffice import repository as repo
from app.modules.m7_backoffice import totp

MOT_DE_PASSE_MIN = 12


def _demander_mot_de_passe() -> str:
    premier = getpass.getpass("Mot de passe (12 caractères au moins) : ")
    if len(premier) < MOT_DE_PASSE_MIN:
        raise SystemExit("Mot de passe trop court.")
    if getpass.getpass("Confirmation : ") != premier:
        raise SystemExit("Les deux saisies diffèrent.")
    return premier


async def creer(email: str, nom_affiche: str, mot_de_passe: str) -> str:
    """Crée le membre et retourne son secret TOTP (à transmettre une seule fois)."""
    secret = totp.generer_secret()
    empreinte = await hash_password(mot_de_passe)
    async with backoffice_transaction() as s:
        await repo.creer_membre(
            s, email=email, nom_affiche=nom_affiche, password_hash=empreinte, totp_secret=secret
        )
    return secret


async def desactiver(email: str) -> bool:
    async with backoffice_transaction() as s:
        return await repo.desactiver_membre(s, email)


async def _principal(args: argparse.Namespace) -> int:
    try:
        if args.commande == "creer":
            try:
                secret = await creer(args.email, args.nom, _demander_mot_de_passe())
            except IntegrityError:
                print("Un membre utilise déjà cet email.", file=sys.stderr)
                return 1
            print("Membre créé. À saisir dans l'application d'authentification (une seule fois) :")
            print(f"  secret : {secret}")
            print(f"  URI    : {totp.uri_provisionnement(secret, args.email.strip().lower())}")
            return 0
        if await desactiver(args.email):
            print("Membre désactivé.")
            return 0
        print("Aucun membre actif avec cet email.", file=sys.stderr)
        return 1
    finally:
        await dispose_engines()


def main() -> None:
    parser = argparse.ArgumentParser(description="Comptes de l'équipe du back-office.")
    commandes = parser.add_subparsers(dest="commande", required=True)
    creation = commandes.add_parser("creer", help="créer un membre (mot de passe + TOTP)")
    creation.add_argument("--email", required=True)
    creation.add_argument("--nom", required=True, help="nom affiché dans le journal")
    desactivation = commandes.add_parser("desactiver", help="retirer l'accès d'un membre")
    desactivation.add_argument("--email", required=True)
    raise SystemExit(asyncio.run(_principal(parser.parse_args())))


if __name__ == "__main__":
    main()
