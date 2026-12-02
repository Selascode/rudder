"""Contrat public de m4_clients : SEULE interface que les autres modules (m5) utilisent.

Lecture uniquement : aucun autre module n'écrit dans `client` ni `chantier`. Les objets
rendus sont des dataclasses immuables, jamais des lignes SQL ni des modèles de l'API.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m4_clients import repository as repo


@dataclass(frozen=True, slots=True)
class ClientDevis:
    id: UUID
    nom_ou_raison_sociale: str
    type_client: str  # PARTICULIER ou PRO : choix des mentions B2C / B2B (RG_07)
    siret: str | None
    email: str | None
    telephone: str | None
    adresse_facturation: str | None  # exigée non vide à la validation du devis (US-15)


@dataclass(frozen=True, slots=True)
class ChantierDevis:
    id: UUID
    client_id: UUID
    libelle: str
    adresse_chantier: str


async def trouver_client_actif(s: AsyncSession, client_id: UUID) -> ClientDevis | None:
    """Client ACTIF de l'entreprise courante (contexte tenant de `s`), sinon None."""
    ligne = await repo.lire_client(s, client_id)
    if ligne is None or not ligne["actif"]:
        return None
    return ClientDevis(
        id=ligne["id"],
        nom_ou_raison_sociale=ligne["nom_ou_raison_sociale"],
        type_client=ligne["type_client"],
        siret=ligne["siret"],
        email=ligne["email"],
        telephone=ligne["telephone"],
        adresse_facturation=ligne["adresse_facturation"],
    )


async def trouver_chantier_actif(s: AsyncSession, chantier_id: UUID) -> ChantierDevis | None:
    """Chantier ACTIF de l'entreprise courante, sinon None. m5 vérifie que `client_id`
    correspond au client du devis (contrainte composite côté base)."""
    ligne = await repo.lire_chantier(s, chantier_id)
    if ligne is None or not ligne["actif"]:
        return None
    return ChantierDevis(
        id=ligne["id"],
        client_id=ligne["client_id"],
        libelle=ligne["libelle"],
        adresse_chantier=ligne["adresse_chantier"],
    )
