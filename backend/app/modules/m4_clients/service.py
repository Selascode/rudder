"""Règles métier des clients, chantiers et dossier client (US-34, US-35, RG_06)."""

import asyncio
import logging
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import TenantContext
from app.core.erreurs_sql import (
    CHECK_VIOLATION,
    FOREIGN_KEY_VIOLATION,
    contrainte_violee,
    sqlstate,
)
from app.core.storage import StorageError, deposer_objet, lire_objet, supprimer_objet
from app.modules.m4_clients import repository as repo
from app.modules.m4_clients.photo import (
    PhotoFormatRefuse,
    PhotoIllisible,
    PhotoTropLourde,
    normaliser_photo,
)
from app.modules.m4_clients.schemas import (
    ChantierCreate,
    ChantierOut,
    ChantierUpdate,
    ClientCreate,
    ClientDetail,
    ClientOut,
    ClientUpdate,
    CompteurClients,
    DevisClientOut,
    DossierClientCompletOut,
    EvenementChronologieClient,
    FactureClientOut,
    IndicateursDossierClient,
    InterventionClientOut,
    NoteCreate,
    PieceDossierOut,
    TypeClient,
)
from app.modules.m5_devis import contrat as m5_contrat
from app.modules.m9_planning import contrat as m9_contrat
from app.modules.m10_facturation import contrat as m10_contrat

logger = logging.getLogger(__name__)

_CLIENT_INTROUVABLE = "Client introuvable"
_CHANTIER_INTROUVABLE = "Chantier introuvable"
_PIECE_INTROUVABLE = "Pièce introuvable"
_SIRET_PRO = "Le SIRET n'est accepté que pour un client professionnel (PRO)"
_STOCKAGE_INDISPONIBLE = "Stockage de fichiers momentanément indisponible. Réessayez."
MAX_PHOTOS_PAR_DOSSIER = 50


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _prefixe_pieces(entreprise_id: UUID) -> str:
    """Clé rangée sous `medias/{entreprise_id}/pieces/` : purgée automatiquement à la
    clôture RGPD (US-46) par `m1_auth.service.purger_fichiers_entreprise_s3`."""
    return f"{get_settings().S3_PREFIX_MEDIAS}{entreprise_id}/pieces/"


async def supprimer_photo_s3_sans_echouer(cle: str) -> None:
    """Nettoyage S3 en arrière-plan après suppression d'une photo (best-effort)."""
    try:
        await supprimer_objet(cle)
    except (StorageError, MissingSettingError):
        logger.warning("Suppression S3 différée impossible pour %s", cle)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


async def lister_clients(
    s: AsyncSession,
    *,
    q: str | None,
    type_client: TypeClient | None,
    inclure_inactifs: bool,
    avec_devis_en_cours: bool = False,
    decalage: int = 0,
) -> list[ClientOut]:
    en_cours = await m5_contrat.devis_en_cours_par_client(s)
    ids_filtres = list(en_cours.keys()) if avec_devis_en_cours else None
    lignes = await repo.lister_clients(
        s,
        q=q.strip() if q else None,
        type_client=type_client,
        inclure_inactifs=inclure_inactifs,
        ids=ids_filtres,
        decalage=decalage,
    )
    return [
        ClientOut.model_validate({**r, "nb_devis_en_cours": en_cours.get(r["id"], 0)})
        for r in lignes
    ]


async def compter_clients(s: AsyncSession) -> CompteurClients:
    return CompteurClients(clients=await repo.compter_clients(s))


async def lire_client(s: AsyncSession, client_id: UUID) -> ClientDetail:
    ligne = await repo.lire_client(s, client_id)
    if ligne is None:  # inexistant ou d'une autre entreprise (RLS) : même réponse
        raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)
    chantiers = await repo.lister_chantiers_actifs(s, client_id)
    devis = await m5_contrat.devis_du_client(s, client_id)
    pieces = await repo.lister_pieces_dossier(s, client_id)
    en_cours = sum(1 for d in devis if d.statut in ("BROUILLON", "A_VALIDER", "VALIDE", "ENVOYE"))
    return ClientDetail.model_validate(
        {
            **ligne,
            "nb_devis_en_cours": en_cours,
            "chantiers": [ChantierOut.model_validate(c) for c in chantiers],
            "devis": [DevisClientOut.model_validate(d) for d in devis],
            "pieces": [PieceDossierOut.model_validate(p) for p in pieces],
        }
    )


async def creer_client(s: AsyncSession, data: ClientCreate) -> ClientDetail:
    """Client et premier chantier facultatif dans la MÊME transaction : tout ou rien."""
    champs = data.model_dump(exclude={"chantier"})
    client = await repo.creer_client(s, champs)
    chantiers = []
    if data.chantier is not None:
        chantiers.append(await repo.creer_chantier(s, client["id"], data.chantier.model_dump()))
    return ClientDetail.model_validate(
        {
            **client,
            "nb_devis_en_cours": 0,
            "chantiers": [ChantierOut.model_validate(c) for c in chantiers],
            "devis": [],
            "pieces": [],
        }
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


# ---------------------------------------------------------------------------
# Photos et notes du dossier client / chantier (US-35)
# ---------------------------------------------------------------------------


async def _resoudre_parent(
    s: AsyncSession, client_id: UUID, chantier_id: UUID | None
) -> tuple[UUID | None, UUID | None]:
    """Vérifie le client (et le chantier s'il est fourni) et retourne exactement UN parent
    (contrainte `ck_pj_parent` du MPD : soit `client_id`, soit `chantier_id`)."""
    if await repo.lire_client(s, client_id) is None:
        raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)
    if chantier_id is None:
        return client_id, None
    chantier = await repo.lire_chantier(s, chantier_id)
    if chantier is None or chantier["client_id"] != client_id:
        raise _http(status.HTTP_404_NOT_FOUND, _CHANTIER_INTROUVABLE)
    return None, chantier_id


async def lister_pieces(s: AsyncSession, client_id: UUID) -> list[PieceDossierOut]:
    if await repo.lire_client(s, client_id) is None:
        raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)
    lignes = await repo.lister_pieces_dossier(s, client_id)
    return [PieceDossierOut.model_validate(r) for r in lignes]


async def ajouter_note(s: AsyncSession, client_id: UUID, data: NoteCreate) -> PieceDossierOut:
    cible_client, cible_chantier = await _resoudre_parent(s, client_id, data.chantier_id)
    piece_id = await repo.inserer_note_dossier(
        s,
        client_id=cible_client,
        chantier_id=cible_chantier,
        texte_note=data.texte_note,
    )
    ligne = await repo.lire_piece(s, piece_id)
    if ligne is None:  # pragma: no cover
        raise _http(status.HTTP_404_NOT_FOUND, _PIECE_INTROUVABLE)
    return PieceDossierOut.model_validate(ligne)


async def ajouter_photo(
    s: AsyncSession,
    ctx: TenantContext,
    client_id: UUID,
    contenu: bytes,
    *,
    chantier_id: UUID | None = None,
) -> PieceDossierOut:
    cible_client, cible_chantier = await _resoudre_parent(s, client_id, chantier_id)
    if await repo.compter_photos_dossier(s, client_id) >= MAX_PHOTOS_PAR_DOSSIER:
        raise _http(
            status.HTTP_409_CONFLICT,
            f"Limite atteinte : {MAX_PHOTOS_PAR_DOSSIER} photos maximum par dossier client.",
        )
    try:
        photo = await asyncio.to_thread(normaliser_photo, contenu)
    except PhotoTropLourde as exc:
        raise _http(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None
    except PhotoFormatRefuse as exc:
        raise _http(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except PhotoIllisible as exc:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None

    cle = f"{_prefixe_pieces(ctx.entreprise_id)}{uuid4()}.{photo.extension}"
    try:
        await deposer_objet(cle, photo.contenu, photo.type_mime)
    except (StorageError, MissingSettingError):
        logger.exception("Dépôt de photo impossible")
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None

    piece_id = await repo.inserer_photo_dossier(
        s,
        client_id=cible_client,
        chantier_id=cible_chantier,
        fichier_url=cle,
        taille_octets=len(photo.contenu),
    )
    ligne = await repo.lire_piece(s, piece_id)
    if ligne is None:  # pragma: no cover
        raise _http(status.HTTP_404_NOT_FOUND, _PIECE_INTROUVABLE)
    return PieceDossierOut.model_validate(ligne)


async def lire_photo_contenu(
    s: AsyncSession, ctx: TenantContext, piece_id: UUID
) -> tuple[bytes, str]:
    """Lit les octets S3 d'une photo de dossier client/chantier sous RLS (US-35)."""
    ligne = await repo.lire_piece(s, piece_id)
    if ligne is None or ligne["type_element"] != "PHOTO" or not ligne["fichier_url"]:
        raise _http(status.HTTP_404_NOT_FOUND, _PIECE_INTROUVABLE)
    cle = str(ligne["fichier_url"])
    # Défense en profondeur : la clé doit appartenir au préfixe du tenant courant.
    if not cle.startswith(_prefixe_pieces(ctx.entreprise_id)):
        raise _http(status.HTTP_404_NOT_FOUND, _PIECE_INTROUVABLE)
    type_mime = "image/png" if cle.endswith(".png") else "image/jpeg"
    try:
        octets = await lire_objet(cle)
    except (StorageError, MissingSettingError):
        logger.exception("Lecture de photo impossible")
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _STOCKAGE_INDISPONIBLE) from None
    return octets, type_mime


async def supprimer_piece(s: AsyncSession, piece_id: UUID) -> str | None:
    """Supprime la pièce en base ; retourne sa clé S3 si c'était une PHOTO."""
    supprimee = await repo.supprimer_piece_dossier(s, piece_id)
    if supprimee is None:
        raise _http(status.HTTP_404_NOT_FOUND, _PIECE_INTROUVABLE)
    if supprimee["type_element"] == "PHOTO" and supprimee["fichier_url"]:
        return str(supprimee["fichier_url"])
    return None


async def dossier_complet(s: AsyncSession, client_id: UUID) -> DossierClientCompletOut:
    """US-36 : agrège devis, factures, interventions, notes/photos et KPI Decimal."""
    detail = await lire_client(s, client_id)
    factures = await m10_contrat.factures_du_client(s, client_id)
    interventions = await m9_contrat.interventions_du_client(s, client_id)

    centime = Decimal("0.01")
    total_devis_acceptes = sum(
        (d.total_ttc or Decimal(0) for d in detail.devis if d.statut == "ACCEPTE"),
        Decimal("0.00"),
    ).quantize(centime, rounding=ROUND_HALF_UP)

    factures_actives = [
        f
        for f in factures
        if f.statut not in ("BROUILLON", "ANNULEE") and f.type_facture != "AVOIR"
    ]
    total_facture = sum(
        (f.total_ttc - f.montant_avoirs_ttc for f in factures_actives), Decimal("0.00")
    ).quantize(centime, rounding=ROUND_HALF_UP)
    total_encaisse = sum((f.montant_regle_ttc for f in factures_actives), Decimal("0.00")).quantize(
        centime, rounding=ROUND_HALF_UP
    )
    reste_facturer = max(Decimal("0.00"), total_devis_acceptes - total_facture).quantize(
        centime, rounding=ROUND_HALF_UP
    )
    reste_encaisser = max(Decimal("0.00"), total_facture - total_encaisse).quantize(
        centime, rounding=ROUND_HALF_UP
    )

    evenements: list[EvenementChronologieClient] = []
    for d in detail.devis:
        evenements.append(
            EvenementChronologieClient(
                type_evenement="DEVIS",
                horodatage=d.created_at,
                titre=f"Devis {d.numero or f'brouillon v{d.numero_version}'}",
                sous_titre=d.objet,
                statut=d.statut,
                montant_ttc=d.total_ttc,
                reference_id=d.id,
            )
        )
    for f in factures:
        evenements.append(
            EvenementChronologieClient(
                type_evenement="FACTURE",
                horodatage=f.created_at,
                titre=f"{f.type_facture.capitalize()} {f.numero or 'brouillon'}",
                sous_titre=f.objet,
                statut=f.statut,
                montant_ttc=f.total_ttc,
                reference_id=f.id,
            )
        )
    for iv in interventions:
        evenements.append(
            EvenementChronologieClient(
                type_evenement="INTERVENTION",
                horodatage=iv.date_debut,
                titre=iv.titre,
                sous_titre=iv.notes,
                statut=iv.statut,
                reference_id=iv.id,
            )
        )
    for p in detail.pieces:
        evenements.append(
            EvenementChronologieClient(
                type_evenement="PIECE",
                horodatage=p.created_at,
                titre="Photo chantier" if p.type_element == "PHOTO" else "Note dossier",
                sous_titre=p.texte_note or p.chantier_libelle,
                reference_id=p.id,
            )
        )
    evenements.sort(
        key=lambda e: (
            e.horodatage.astimezone(UTC)
            if e.horodatage.tzinfo
            else datetime.combine(e.horodatage.date(), e.horodatage.time(), tzinfo=UTC)
        ),
        reverse=True,
    )

    return DossierClientCompletOut(
        client=detail,
        indicateurs=IndicateursDossierClient(
            total_devis_acceptes_ttc=total_devis_acceptes,
            total_facture_ttc=total_facture,
            total_encaisse_ttc=total_encaisse,
            reste_a_facturer_ttc=reste_facturer,
            reste_a_encaisser_ttc=reste_encaisser,
        ),
        factures=[
            FactureClientOut(
                id=f.id,
                numero=f.numero,
                type_facture=f.type_facture,
                statut=f.statut,
                objet=f.objet,
                total_ttc=f.total_ttc,
                montant_regle_ttc=f.montant_regle_ttc,
                pdp_statut=f.pdp_statut,
                date_emission=f.date_emission,
                date_echeance=f.date_echeance,
                created_at=f.created_at,
            )
            for f in factures
        ],
        interventions=[
            InterventionClientOut(
                id=iv.id,
                titre=iv.titre,
                date_debut=iv.date_debut,
                date_fin=iv.date_fin,
                statut=iv.statut,
                chantier_id=iv.chantier_id,
                devis_id=iv.devis_id,
                notes=iv.notes,
            )
            for iv in interventions
        ],
        chronologie=evenements,
    )
