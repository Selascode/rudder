"""Règles métier des clients et chantiers (fiche client minimale, RG_06)."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.erreurs_sql import (
    CHECK_VIOLATION,
    FOREIGN_KEY_VIOLATION,
    contrainte_violee,
    sqlstate,
)
from app.modules.m4_clients import repository as repo
from app.modules.m4_clients.schemas import (
    ChantierCreate,
    ChantierOut,
    ChantierUpdate,
    ClientCreate,
    ClientDetail,
    ClientOut,
    ClientUpdate,
    CompteurClients,
    TypeClient,
)

_CLIENT_INTROUVABLE = "Client introuvable"
_CHANTIER_INTROUVABLE = "Chantier introuvable"
_SIRET_PRO = "Le SIRET n'est accepté que pour un client professionnel (PRO)"


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


async def lister_clients(
    s: AsyncSession, *, q: str | None, type_client: TypeClient | None, inclure_inactifs: bool
) -> list[ClientOut]:
    lignes = await repo.lister_clients(
        s,
        q=q.strip() if q else None,
        type_client=type_client,
        inclure_inactifs=inclure_inactifs,
    )
    return [ClientOut.model_validate(r) for r in lignes]


async def compter_clients(s: AsyncSession) -> CompteurClients:
    return CompteurClients(clients=await repo.compter_clients(s))


async def lire_client(s: AsyncSession, client_id: UUID) -> ClientDetail:
    ligne = await repo.lire_client(s, client_id)
    if ligne is None:  # inexistant ou d'une autre entreprise (RLS) : même réponse
        raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)
    chantiers = await repo.lister_chantiers_actifs(s, client_id)
    return ClientDetail.model_validate(
        {**ligne, "chantiers": [ChantierOut.model_validate(c) for c in chantiers]}
    )


async def creer_client(s: AsyncSession, data: ClientCreate) -> ClientDetail:
    """Client et premier chantier facultatif dans la MÊME transaction : tout ou rien."""
    champs = data.model_dump(exclude={"chantier"})
    client = await repo.creer_client(s, champs)
    chantiers = []
    if data.chantier is not None:
        chantiers.append(await repo.creer_chantier(s, client["id"], data.chantier.model_dump()))
    return ClientDetail.model_validate(
        {**client, "chantiers": [ChantierOut.model_validate(c) for c in chantiers]}
    )


async def modifier_client(s: AsyncSession, client_id: UUID, data: ClientUpdate) -> ClientDetail:
    champs = data.model_dump(exclude_unset=True)
    if champs:
        try:
            ligne = await repo.modifier_client(s, client_id, champs)
        except IntegrityError as exc:
            # Ex. : passage en PARTICULIER d'un client qui garde son SIRET.
            if sqlstate(exc) == CHECK_VIOLATION and contrainte_violee(exc, "ck_client_siret"):
                raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, _SIRET_PRO) from None
            raise
        if ligne is None:
            raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)
    return await lire_client(s, client_id)


# ---------------------------------------------------------------------------
# Chantier
# ---------------------------------------------------------------------------


async def ajouter_chantier(s: AsyncSession, client_id: UUID, data: ChantierCreate) -> ChantierOut:
    if await repo.lire_client(s, client_id) is None:
        raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)
    try:
        ligne = await repo.creer_chantier(s, client_id, data.model_dump())
    except IntegrityError as exc:
        # Filet de sécurité : fk_chantier_client refuse le client d'une autre entreprise.
        if sqlstate(exc) == FOREIGN_KEY_VIOLATION:
            raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE) from None
        raise
    return ChantierOut.model_validate(ligne)


async def lire_chantier(s: AsyncSession, chantier_id: UUID) -> ChantierOut:
    ligne = await repo.lire_chantier(s, chantier_id)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _CHANTIER_INTROUVABLE)
    return ChantierOut.model_validate(ligne)


async def modifier_chantier(
    s: AsyncSession, chantier_id: UUID, data: ChantierUpdate
) -> ChantierOut:
    champs = data.model_dump(exclude_unset=True)
    if not champs:
        return await lire_chantier(s, chantier_id)
    ligne = await repo.modifier_chantier(s, chantier_id, champs)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _CHANTIER_INTROUVABLE)
    return ChantierOut.model_validate(ligne)
