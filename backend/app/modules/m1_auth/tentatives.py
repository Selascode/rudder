"""Limite d'essais de connexion (DEC-075), partagée par l'API (artisans) et M7 (équipe).

Les seuils et le comptage vivent en base (migration 0023) : ils valent pour tous les processus.
Seules des empreintes HMAC sont stockées, jamais l'email ni l'adresse IP.

Déroulé : `reserver` AVANT de vérifier le mot de passe, dans une transaction validée avant cette
vérification (sinon le refus annulerait le comptage) ; `effacer` après une connexion réussie.
"""

import hashlib
import hmac
import ipaddress
import logging
import math
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.modules.m1_auth import repository as repo

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Perimetre:
    """Population qui se connecte. Chacune a sa clé : le conteneur back-office ne reçoit pas
    `IP_HASH_PEPPER`, et un même email côté artisan et côté équipe ne partage aucun compteur."""

    nom: str
    cle: Literal["IP_HASH_PEPPER", "BACKOFFICE_JWT_SECRET"]


ARTISAN = Perimetre("ARTISAN", "IP_HASH_PEPPER")
EQUIPE = Perimetre("EQUIPE", "BACKOFFICE_JWT_SECRET")


def _empreinte(perimetre: Perimetre, nature: str, valeur: str) -> str:
    secret = getattr(get_settings(), perimetre.cle)
    if secret is None:
        raise MissingSettingError(f"{perimetre.cle} n'est pas défini")
    message = f"connexion:{perimetre.nom}:{nature}:{valeur}"
    return hmac.new(
        secret.get_secret_value().encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def empreinte_compte(perimetre: Perimetre, email: str) -> str:
    return _empreinte(perimetre, "compte", email.strip().lower())


def empreinte_ip(perimetre: Perimetre, ip: str | None) -> str | None:
    return _empreinte(perimetre, "adresse", _adresse_comptee(ip)) if ip else None


def _adresse_comptee(ip: str) -> str:
    """Un abonné IPv6 dispose d'un /64 entier : c'est ce réseau qui est compté."""
    try:
        adresse = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if isinstance(adresse, ipaddress.IPv6Address):
        if adresse.ipv4_mapped is None:
            return str(ipaddress.ip_network((int(adresse), 64), strict=False))
        return str(adresse.ipv4_mapped)
    return str(adresse)


async def reserver(
    s: AsyncSession,
    perimetre: Perimetre,
    email: str,
    ip: str | None,
    utilisateur_id: UUID | None = None,
) -> None:
    """Compte un essai, ou lève un 429 identique que le compte existe ou non."""
    attente = await repo.reserver_tentative_connexion(
        s, empreinte_compte(perimetre, email), empreinte_ip(perimetre, ip), utilisateur_id
    )
    if attente == 0:
        return
    logger.warning("Connexion %s refusée : trop de tentatives", perimetre.nom)
    minutes = math.ceil(attente / 60)
    raise HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Trop de tentatives de connexion. "
        f"Réessayez dans {minutes} minute{'s' if minutes > 1 else ''}.",
        headers={"Retry-After": str(attente)},
    )


async def effacer(s: AsyncSession, perimetre: Perimetre, email: str, ip: str | None) -> None:
    await repo.effacer_tentatives_connexion(
        s, empreinte_compte(perimetre, email), empreinte_ip(perimetre, ip)
    )
