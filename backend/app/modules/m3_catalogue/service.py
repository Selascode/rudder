"""Règles métier du catalogue (US-23, US-24, US-25, RG_02)."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.erreurs_sql import UNIQUE_VIOLATION, contrainte_violee, sqlstate
from app.modules.m3_catalogue import repository as repo
from app.modules.m3_catalogue.import_csv import FichierInvalide, lire_fichier
from app.modules.m3_catalogue.schemas import (
    ErreurImport,
    PrestationCreate,
    PrestationOut,
    PrestationUpdate,
    ResultatImport,
)

_INTROUVABLE = "Prestation introuvable"
_DOUBLON = "Une prestation active porte déjà cette désignation"


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _avec_prix_a_confirmer(champs: dict[str, Any]) -> dict[str, Any]:
    """RG_02 / DEC-019 : `prix_a_confirmer` est vrai si et seulement si le prix est vide.
    Aucun prix par défaut n'est jamais inventé."""
    if "prix_unitaire_ht" in champs:
        champs["prix_a_confirmer"] = champs["prix_unitaire_ht"] is None
    return champs


def _doublon(exc: IntegrityError) -> bool:
    return sqlstate(exc) == UNIQUE_VIOLATION and contrainte_violee(exc, "uq_cat_designation_actif")


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    inclure_inactives: bool,
    actif: bool | None = None,
    decalage: int = 0,
) -> list[PrestationOut]:
    lignes = await repo.lister(
        s,
        q=q.strip() if q else None,
        inclure_inactives=inclure_inactives,
        actif=actif,
        decalage=decalage,
    )
    return [PrestationOut.model_validate(r) for r in lignes]


async def lire(s: AsyncSession, prestation_id: UUID) -> PrestationOut:
    ligne = await repo.lire(s, prestation_id)
    if ligne is None:  # inexistante ou d'une autre entreprise (RLS) : même réponse
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    return PrestationOut.model_validate(ligne)


async def creer(s: AsyncSession, data: PrestationCreate) -> PrestationOut:
    champs = _avec_prix_a_confirmer(data.model_dump())
    try:
        ligne = await repo.creer(s, champs)
    except IntegrityError as exc:
        if _doublon(exc):
            raise _http(status.HTTP_409_CONFLICT, _DOUBLON) from None
        raise
    return PrestationOut.model_validate(ligne)


async def modifier(s: AsyncSession, prestation_id: UUID, data: PrestationUpdate) -> PrestationOut:
    champs = _avec_prix_a_confirmer(data.model_dump(exclude_unset=True))
    if not champs:
        return await lire(s, prestation_id)
    try:
        ligne = await repo.modifier(s, prestation_id, champs)
    except IntegrityError as exc:
        if _doublon(exc):  # renommage ou réactivation en conflit avec une prestation active
            raise _http(status.HTTP_409_CONFLICT, _DOUBLON) from None
        raise
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
    return PrestationOut.model_validate(ligne)


async def importer_csv(s: AsyncSession, contenu: bytes) -> ResultatImport:
    """US-23 : les lignes valides sont importées dans une seule transaction, les autres sont
    rapportées (doc 04, flux 7). Fichier .xlsx ou CSV ; illisible : refusé en entier (422)."""
    try:
        lecture = lire_fichier(contenu)
    except FichierInvalide as exc:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    creees = 0
    for ligne in lecture.lignes:
        champs = _avec_prix_a_confirmer(ligne.prestation.model_dump())
        if await repo.importer(s, champs):
            creees += 1
    return ResultatImport(
        nb_importees=creees,
        nb_mises_a_jour=len(lecture.lignes) - creees,
        erreurs=[
            ErreurImport(numero_ligne=e.numero_ligne, motif_rejet=e.motif_rejet)
            for e in lecture.erreurs
        ],
    )
