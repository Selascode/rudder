"""Règles métier du catalogue (US-23, US-24, US-25, US-26, US-27, RG_02)."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.erreurs_sql import UNIQUE_VIOLATION, contrainte_violee, sqlstate
from app.modules.m3_catalogue import repository as repo
from app.modules.m3_catalogue.import_csv import FichierInvalide, lire_fichier
from app.modules.m3_catalogue.import_pdf import (
    PdfFormatInvalide,
    PdfIllisible,
    PdfTropVolumineux,
    analyser_pdf,
)
from app.modules.m3_catalogue.metiers import CATALOGUES_METIERS, ORDRE_METIERS, MetierCatalogue
from app.modules.m3_catalogue.schemas import (
    ApercuImportPdf,
    CatalogueMetierResume,
    CompteursCatalogue,
    ErreurImport,
    PrestationCreate,
    PrestationOut,
    PrestationPdfProposee,
    PrestationUpdate,
    ResultatCatalogueMetier,
    ResultatImport,
    ValidationImportPdf,
)

_INTROUVABLE = "Prestation introuvable"
_DOUBLON = "Une prestation active porte déjà cette désignation"
_DOUBLON_ALIAS = "Un de ces alias vocaux est déjà utilisé par une autre prestation"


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


def _doublon_alias(exc: IntegrityError) -> bool:
    return sqlstate(exc) == UNIQUE_VIOLATION and contrainte_violee(exc, "uq_alias_terme")


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    inclure_inactives: bool,
    actif: bool | None = None,
    metier: str | None = None,
    decalage: int = 0,
) -> list[PrestationOut]:
    lignes = await repo.lister(
        s,
        q=q.strip() if q else None,
        inclure_inactives=inclure_inactives,
        actif=actif,
        metier=metier,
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
    alias: list[str] = champs.pop("alias", [])
    try:
        prestation_id = await repo.creer(s, champs)
        if alias:
            await repo.remplacer_alias(s, prestation_id, alias)
    except IntegrityError as exc:
        if _doublon(exc):
            raise _http(status.HTTP_409_CONFLICT, _DOUBLON) from None
        if _doublon_alias(exc):
            raise _http(status.HTTP_409_CONFLICT, _DOUBLON_ALIAS) from None
        raise
    return await lire(s, prestation_id)


async def modifier(s: AsyncSession, prestation_id: UUID, data: PrestationUpdate) -> PrestationOut:
    champs = _avec_prix_a_confirmer(data.model_dump(exclude_unset=True))
    alias: list[str] | None = champs.pop("alias", None)
    if not champs and alias is None:
        return await lire(s, prestation_id)
    try:
        if champs:
            modifiee = await repo.modifier(s, prestation_id, champs)
            if modifiee is None:
                raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
        elif await repo.lire(s, prestation_id) is None:
            raise _http(status.HTTP_404_NOT_FOUND, _INTROUVABLE)
        if alias is not None:
            await repo.remplacer_alias(s, prestation_id, alias)
    except IntegrityError as exc:
        if _doublon(exc):  # renommage ou réactivation en conflit avec une prestation active
            raise _http(status.HTTP_409_CONFLICT, _DOUBLON) from None
        if _doublon_alias(exc):
            raise _http(status.HTTP_409_CONFLICT, _DOUBLON_ALIAS) from None
        raise
    return await lire(s, prestation_id)


async def compter_catalogue(s: AsyncSession) -> CompteursCatalogue:
    """Comptages exacts du catalogue actif sans plafond à 200 (E16)."""
    total, par_metier = await repo.compter_actives(s)
    return CompteursCatalogue(total_actives=total, par_metier=par_metier)


def lister_metiers() -> list[CatalogueMetierResume]:
    """Catalogues types BTP disponibles au chargement (US-26)."""
    resumes: list[CatalogueMetierResume] = []
    for code in ORDRE_METIERS:
        cat = CATALOGUES_METIERS[code]
        resumes.append(
            CatalogueMetierResume(
                code=cat.code,
                libelle=cat.libelle,
                description=cat.description,
                nb_prestations=len(cat.prestations),
                exemples=[p.designation for p in cat.prestations[:3]],
            )
        )
    return resumes


async def charger_catalogue_metier(
    s: AsyncSession, code: MetierCatalogue
) -> ResultatCatalogueMetier:
    """Ajoute les prestations types d'un métier (US-26) sans prix (RG_02), idempotent."""
    cat = CATALOGUES_METIERS[code]
    ajoutees = 0
    for modele in cat.prestations:
        creee = await repo.inserer_prestation_metier(
            s,
            designation=modele.designation,
            type_ligne=modele.type_ligne,
            unite=modele.unite,
            metier=cat.code,
            alias=modele.alias,
        )
        if creee:
            ajoutees += 1
    return ResultatCatalogueMetier(
        metier=cat.code,
        libelle=cat.libelle,
        nb_ajoutees=ajoutees,
        nb_deja_presentes=len(cat.prestations) - ajoutees,
    )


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
        champs.pop("alias", None)
        champs.pop("metier", None)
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


def analyser_import_pdf(contenu: bytes) -> ApercuImportPdf:
    """US-28 étape 1 : lit les propositions de tarifs d'un PDF sans rien écrire en base (RG_01)."""
    try:
        analyse = analyser_pdf(contenu)
    except PdfTropVolumineux as exc:
        raise _http(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None
    except PdfFormatInvalide as exc:
        raise _http(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except PdfIllisible as exc:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return ApercuImportPdf(
        nb_pages=analyse.nb_pages,
        lignes=[
            PrestationPdfProposee(
                designation=p.designation,
                type_ligne=p.type_ligne,
                unite=p.unite,
                prix_unitaire_ht=p.prix_unitaire_ht,
                confiance=p.confiance,
                ligne_source=p.ligne_source,
            )
            for p in analyse.lignes
        ],
        avertissements=analyse.avertissements,
    )


async def valider_import_pdf(s: AsyncSession, data: ValidationImportPdf) -> ResultatImport:
    """US-28 étape 2 : importe les prestations vérifiées et validées par l'artisan (RG_01, RG_02).

    Même règle d'upsert que l'import CSV : création ou mise à jour par désignation active, un
    prix vide ne supprime jamais un prix déjà enregistré. Les doublons dans la sélection sont
    rapportés sans annuler le reste.
    """
    creees = 0
    mises_a_jour = 0
    deja_vues: dict[str, int] = {}
    erreurs: list[ErreurImport] = []

    for numero, prestation in enumerate(data.prestations, start=1):
        cle = prestation.designation.lower()
        if cle in deja_vues:
            erreurs.append(
                ErreurImport(
                    numero_ligne=numero,
                    motif_rejet=f"Doublon de la ligne {deja_vues[cle]} de la sélection",
                )
            )
            continue
        deja_vues[cle] = numero
        champs = _avec_prix_a_confirmer(prestation.model_dump())
        champs.pop("alias", None)
        if await repo.importer(s, champs):
            creees += 1
        else:
            mises_a_jour += 1

    return ResultatImport(nb_importees=creees, nb_mises_a_jour=mises_a_jour, erreurs=erreurs)
