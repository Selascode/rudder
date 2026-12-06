"""Routes /admin/* du back-office (DEC-046). Montées UNIQUEMENT par l'application du
conteneur back-office (`app.modules.m7_backoffice.app`), jamais par l'API publique."""

import csv
import io
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import backoffice_transaction
from app.core.mail import EmailSender, get_email_sender, invitation_pilote_email, send_safely
from app.modules.m1_auth import contrat_backoffice as comptes_bo
from app.modules.m1_auth.logo import TAILLE_MAX_OCTETS as LOGO_MAX_OCTETS
from app.modules.m3_catalogue.import_csv import TAILLE_MAX_OCTETS as CATALOGUE_MAX_OCTETS
from app.modules.m7_backoffice import repository as repo
from app.modules.m7_backoffice import securite, service
from app.modules.m7_backoffice.schemas import (
    AbonnementOut,
    AbonnementUpdate,
    CatalogueMetierBoOut,
    ChargerCatalogueMetierRequest,
    CloturePiloteRequest,
    ConnexionEquipe,
    EntreeJournal,
    ImportCatalogueOut,
    InvitationOut,
    JetonEquipe,
    MembreOut,
    Metriques,
    PiloteCreate,
    PiloteCree,
    PiloteDetail,
    PiloteOut,
    PiloteResume,
    ResultatCatalogueMetierBoOut,
    SignalementIAOut,
)
from app.modules.m7_backoffice.securite import SessionEquipe

router = APIRouter(prefix="/admin", tags=["back-office"])

Sender = Annotated[EmailSender, Depends(get_email_sender)]
StatutFiltre = Literal["ACTIF", "SUSPENDU", "CLOTURE"]


async def _transaction_connexion() -> AsyncIterator[AsyncSession]:
    async with backoffice_transaction() as s:
        yield s


@router.post("/connexion", response_model=JetonEquipe)
async def connexion(
    data: ConnexionEquipe,
    s: Annotated[AsyncSession, Depends(_transaction_connexion, scope="function")],
    response: Response,
) -> JetonEquipe:
    """Mot de passe + code TOTP (MFA obligatoire). Réponse 401 unique quel que soit le
    facteur en échec ; un code déjà utilisé est refusé."""
    membre_id = await service.connecter(s, data)
    jeton, duree = securite.creer_jeton(membre_id)
    response.headers["Cache-Control"] = "no-store"
    return JetonEquipe(access_token=jeton, expires_in=duree)


@router.get("/moi", response_model=MembreOut)
async def moi(session: SessionEquipe) -> MembreOut:
    membre, _ = session
    return MembreOut(id=membre.id, nom_affiche=membre.nom_affiche)


# --- Pilotes (US-47) ----------------------------------------------------------


@router.get("/pilotes", response_model=list[PiloteResume])
async def lister_pilotes(
    session: SessionEquipe,
    statut: StatutFiltre | None = None,
    recherche: Annotated[str | None, Query(max_length=100)] = None,
) -> list[PiloteResume]:
    _, s = session
    return await service.lister_pilotes(s, statut=statut, recherche=recherche)


@router.get("/pilotes/{entreprise_id}", response_model=PiloteDetail)
async def lire_pilote(entreprise_id: UUID, session: SessionEquipe) -> PiloteDetail:
    _, s = session
    return await service.detail_pilote(s, entreprise_id)


@router.post("/pilotes", status_code=status.HTTP_201_CREATED, response_model=PiloteCree)
async def creer_pilote(
    data: PiloteCreate, session: SessionEquipe, background: BackgroundTasks, sender: Sender
) -> PiloteCree:
    """Compte clé en main (US-47, doc 04 flux 8) : l'artisan reçoit un lien (72 h) pour
    choisir son mot de passe, puis accepte CGU et politique de confidentialité à sa première
    connexion (US-42). Email envoyé après la validation de la transaction."""
    membre, s = session
    pilote, jeton, email = await service.creer_pilote(s, membre, data)
    background.add_task(
        send_safely, sender, invitation_pilote_email(email, jeton, pilote.nom_commercial)
    )
    return PiloteCree(pilote=pilote, invitation_envoyee_a=email)


@router.post("/pilotes/{entreprise_id}/invitation", response_model=InvitationOut)
async def renvoyer_invitation(
    entreprise_id: UUID, session: SessionEquipe, background: BackgroundTasks, sender: Sender
) -> InvitationOut:
    """Nouveau lien d'activation ; les précédents sont invalidés."""
    membre, s = session
    jeton, email = await service.renvoyer_invitation(s, membre, entreprise_id)
    pilote = await service.detail_pilote(s, entreprise_id)
    background.add_task(
        send_safely, sender, invitation_pilote_email(email, jeton, pilote.nom_commercial)
    )
    return InvitationOut(invitation_envoyee_a=email)


@router.post("/pilotes/{entreprise_id}/cloturer", response_model=PiloteOut)
async def cloturer_pilote(
    entreprise_id: UUID,
    data: CloturePiloteRequest,
    session: SessionEquipe,
    background: BackgroundTasks,
) -> PiloteOut:
    """Clôture et anonymisation RGPD irréversible d'un pilote (US-46, B01).
    Purge les logos et audios sur S3 après validation ; conserve les devis validés."""
    membre, s = session
    pilote = await service.cloturer_pilote(s, membre, entreprise_id, data)
    background.add_task(comptes_bo.purger_fichiers_entreprise_s3, entreprise_id)
    return pilote


@router.put("/pilotes/{entreprise_id}/logo", response_model=PiloteOut)
async def deposer_logo(
    entreprise_id: UUID,
    fichier: Annotated[UploadFile, File(description="Logo PNG ou JPG, 2 Mo au plus")],
    session: SessionEquipe,
) -> PiloteOut:
    membre, s = session
    contenu = await fichier.read(LOGO_MAX_OCTETS + 1)
    return await service.deposer_logo(s, membre, entreprise_id, contenu)


@router.post("/pilotes/{entreprise_id}/catalogue", response_model=ImportCatalogueOut)
async def importer_catalogue(
    entreprise_id: UUID,
    fichier: Annotated[
        UploadFile, File(description="Classeur .xlsx ou CSV de prestations, 1 Mo au plus")
    ],
    session: SessionEquipe,
) -> ImportCatalogueOut:
    """Catalogue de départ du pilote : mêmes règles que l'import de l'artisan (US-23)."""
    membre, s = session
    contenu = await fichier.read(CATALOGUE_MAX_OCTETS + 1)
    return await service.importer_catalogue(s, membre, entreprise_id, contenu)


@router.get("/catalogue/metiers", response_model=list[CatalogueMetierBoOut])
async def lister_metiers_catalogue(_: SessionEquipe) -> list[CatalogueMetierBoOut]:
    """Catalogues types BTP disponibles pour pré-remplir un pilote (US-26, B02)."""
    return service.lister_metiers_catalogue()


@router.post(
    "/pilotes/{entreprise_id}/catalogue-metier",
    response_model=ResultatCatalogueMetierBoOut,
)
async def charger_catalogue_metier(
    entreprise_id: UUID,
    data: ChargerCatalogueMetierRequest,
    session: SessionEquipe,
) -> ResultatCatalogueMetierBoOut:
    """Charge un catalogue de départ par métier sur le compte d'un pilote (US-26, B02)."""
    membre, s = session
    return await service.charger_catalogue_metier(s, membre, entreprise_id, data)


# --- Abonnement (US-49) -------------------------------------------------------


@router.patch("/entreprises/{entreprise_id}/abonnement", response_model=AbonnementOut)
async def changer_abonnement(
    entreprise_id: UUID, data: AbonnementUpdate, session: SessionEquipe
) -> AbonnementOut:
    membre, s = session
    return await service.changer_abonnement(s, membre, entreprise_id, data)


# --- Journal ------------------------------------------------------------------

_Filtres = tuple[UUID | None, str | None, str | None, datetime | None]


def _filtres(
    entreprise_id: UUID | None = None,
    acteur_type: Literal["EQUIPE", "UTILISATEUR", "SYSTEME"] | None = None,
    action: Annotated[str | None, Query(max_length=40)] = None,
    avant: datetime | None = None,
) -> _Filtres:
    return entreprise_id, acteur_type, action, avant


@router.get("/journal", response_model=list[EntreeJournal])
async def lire_journal(
    session: SessionEquipe,
    filtres: Annotated[_Filtres, Depends(_filtres)],
    limite: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[EntreeJournal]:
    """Actions de l'équipe, du système et des artisans tracées par le MPD, plus récentes
    d'abord ; `avant` pagine (horodatage de la dernière entrée lue)."""
    _, s = session
    entreprise_id, acteur_type, action, avant = filtres
    lignes = await repo.lire_journal(
        s,
        entreprise_id=entreprise_id,
        acteur_type=acteur_type,
        action=action,
        avant=avant,
        limite=limite,
    )
    return [service.entree_journal(lg) for lg in lignes]


def _cellule(valeur: object) -> str:
    """Neutralise l'injection de formule à l'ouverture dans un tableur."""
    texte = "" if valeur is None else str(valeur)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@", "\t", "\r") else texte


@router.get("/journal/export", response_class=Response)
async def exporter_journal(
    session: SessionEquipe, filtres: Annotated[_Filtres, Depends(_filtres)]
) -> Response:
    """Export CSV (10 000 entrées au plus) pour un contrôle ou une demande d'audit."""
    _, s = session
    entreprise_id, acteur_type, action, avant = filtres
    lignes = await repo.lire_journal(
        s,
        entreprise_id=entreprise_id,
        acteur_type=acteur_type,
        action=action,
        avant=avant,
        limite=10_000,
    )
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";")
    ecrivain.writerow(
        ["horodatage", "entreprise_id", "entreprise", "acteur_type", "acteur", "action", "details"]
    )
    for lg in lignes:
        e = service.entree_journal(lg)
        ecrivain.writerow(
            [
                _cellule(v)
                for v in (
                    e.horodatage.isoformat(),
                    e.entreprise_id,
                    e.nom_commercial,
                    e.acteur_type,
                    e.acteur,
                    e.action,
                    json.dumps(e.details, ensure_ascii=False) if e.details else "",
                )
            ]
        )
    return Response(
        content=tampon.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="journal-administration.csv"',
            "Cache-Control": "no-store",
        },
    )


# --- Métriques (US-48) --------------------------------------------------------


@router.get("/metriques", response_model=Metriques)
async def lire_metriques(
    session: SessionEquipe, jours: Annotated[int, Query(ge=1, le=365)] = 30
) -> Metriques:
    """Indicateurs agrégés par pilote : nombres, taux et durées, sans contenu de devis."""
    _, s = session
    return await service.metriques(s, jours)


# --- Signalements d'erreur IA (US-12) -----------------------------------------


@router.get("/signalements", response_model=list[SignalementIAOut])
async def lister_signalements(
    session: SessionEquipe,
    entreprise_id: UUID | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[SignalementIAOut]:
    """Signalements d'erreur IA déposés par les artisans (objet et commentaire, US-12)."""
    _, s = session
    return await service.lister_signalements(s, entreprise_id=entreprise_id, limite=limite)
