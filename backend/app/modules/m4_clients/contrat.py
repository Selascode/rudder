"""Contrat public de m4_clients : SEULE interface que les autres modules (m2, m5) utilisent.

Aucun autre module n'écrit dans `client`, `chantier` ni `piece_jointe_note` : il passe par
ces fonctions. Les objets rendus sont des dataclasses immuables, jamais des lignes SQL ni des
modèles de l'API.
"""

import unicodedata
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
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


# Civilités ignorées pour comparer un nom cité (« M. Garnier ») à une fiche (« Garnier »).
_CIVILITES = frozenset(
    {"m", "mr", "monsieur", "mme", "madame", "mlle", "mademoiselle", "mm", "messieurs", "mesdames"}
)


def mots_du_nom(nom: str) -> tuple[str, ...]:
    """Mots d'un nom, sans accents, casse, ponctuation ni civilité, triés : « M. Jean
    Garnier » et « Garnier Jean » donnent les mêmes mots."""
    decompose = unicodedata.normalize("NFKD", nom.casefold())
    lettres = "".join(c if c.isalnum() else " " for c in decompose if not unicodedata.combining(c))
    return tuple(sorted(m for m in lettres.split() if m not in _CIVILITES))


async def client_au_nom(s: AsyncSession, nom: str) -> UUID | None:
    """Client ACTIF de l'entreprise courante qui porte exactement ce nom (mêmes mots, à la
    civilité, à l'ordre, aux accents et à la casse près), s'il est le SEUL ; sinon None.
    Jamais de rapprochement approché : un client voisin n'est pas rattaché (DEC-049)."""
    mots = mots_du_nom(nom)
    if not mots:
        return None
    # Pré-filtre en base sur le mot le plus long, comparaison exacte ici.
    candidats = await repo.lister_clients(
        s, q=max(mots, key=len), type_client=None, inclure_inactifs=False
    )
    trouves = [c["id"] for c in candidats if mots_du_nom(c["nom_ou_raison_sociale"]) == mots]
    return trouves[0] if len(trouves) == 1 else None


@dataclass(frozen=True, slots=True)
class NoteDevis:
    """Note interne d'un devis (remarques de la dictée, DEC-050) : jamais imprimée."""

    id: UUID
    texte: str
    created_at: datetime


NOTE_LONGUEUR_MAX = 1000


async def ajouter_note_devis(s: AsyncSession, devis_id: UUID, texte: str) -> None:
    """Note interne rattachée au devis (contexte tenant de `s`). Texte vide : rien."""
    texte = " ".join(texte.split())[:NOTE_LONGUEUR_MAX]
    if texte:
        await repo.ajouter_note_devis(s, devis_id, texte)


async def notes_du_devis(s: AsyncSession, devis_id: UUID) -> list[NoteDevis]:
    return [
        NoteDevis(id=n["id"], texte=n["texte_note"], created_at=n["created_at"])
        for n in await repo.notes_devis(s, devis_id)
    ]


async def exporter_clients(s: AsyncSession) -> list[dict[str, object]]:
    """Export complet des clients et chantiers de l'entreprise courante sous RLS (US-46)."""
    clients = (
        (
            await s.execute(
                text(
                    "SELECT id, nom_ou_raison_sociale, type_client, siret, email, telephone, "
                    "adresse_facturation, actif, created_at FROM client "
                    "ORDER BY lower(nom_ou_raison_sociale), id"
                )
            )
        )
        .mappings()
        .all()
    )
    chantiers = (
        (
            await s.execute(
                text(
                    "SELECT id, client_id, libelle, adresse_chantier, notes_acces, actif, "
                    "created_at FROM chantier ORDER BY created_at, id"
                )
            )
        )
        .mappings()
        .all()
    )
    par_client: dict[UUID, list[dict[str, object]]] = {}
    for ch in chantiers:
        par_client.setdefault(ch["client_id"], []).append(
            {
                "id": str(ch["id"]),
                "libelle": ch["libelle"],
                "adresse_chantier": ch["adresse_chantier"],
                "notes_acces": ch["notes_acces"],
                "actif": bool(ch["actif"]),
                "created_at": ch["created_at"].isoformat(),
            }
        )
    return [
        {
            "id": str(c["id"]),
            "nom_ou_raison_sociale": c["nom_ou_raison_sociale"],
            "type_client": c["type_client"],
            "siret": c["siret"],
            "email": c["email"],
            "telephone": c["telephone"],
            "adresse_facturation": c["adresse_facturation"],
            "actif": bool(c["actif"]),
            "created_at": c["created_at"].isoformat(),
            "chantiers": par_client.get(c["id"], []),
        }
        for c in clients
    ]
