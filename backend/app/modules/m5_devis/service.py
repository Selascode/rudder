"""Règles métier des devis : création, lignes, totaux et cycle de vie (RG_01 à RG_05).

Les totaux sont recalculés par le moteur `calcul` après CHAQUE modification, dans la même
transaction (RG_03). Les triggers du MPD restent le dernier rempart : ce module annonce
les mêmes contrôles avec des messages clairs, et traduit tout refus de la base en 409.
"""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, TypeGuard, get_args
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import RowMapping
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.erreurs_sql import CHECK_VIOLATION, UNIQUE_VIOLATION, message_pg, sqlstate
from app.modules.m1_auth import contrat as m1
from app.modules.m2_ia import contrat as m2
from app.modules.m3_catalogue import contrat as m3
from app.modules.m3_catalogue.schemas import TypeLigne, Unite
from app.modules.m4_clients import contrat as m4
from app.modules.m5_devis import repository as repo
from app.modules.m5_devis.calcul import CalculImpossible, LigneACalculer, Remise, calculer
from app.modules.m5_devis.schemas import (
    AvenantCreate,
    CompteursDevis,
    DevisCreate,
    DevisDetail,
    DevisRelancesUpdate,
    DevisResume,
    DevisSansPrix,
    DevisUpdate,
    DupliquerIn,
    LigneCreate,
    LigneOut,
    LigneUpdate,
    NoteOut,
    RemiseIn,
    RemiseOut,
    Statut,
    SuggestionOubliOut,
    TotalTvaOut,
    VersionOut,
)

MODIFIABLES = ("BROUILLON", "A_VALIDER")
_DEVIS_INTROUVABLE = "Devis introuvable"
_LIGNE_INTROUVABLE = "Ligne introuvable"
_CLIENT_INTROUVABLE = "Client introuvable"
_CHANTIER_INTROUVABLE = "Chantier introuvable"
_PRESTATION_INTROUVABLE = "Prestation introuvable"
_FIGE = "Ce devis est validé : il ne se modifie plus. Créez une nouvelle version (RG_05)."
_ARCHIVE = "Ce devis est archivé : il ne se modifie plus."
_VERSION_EN_COURS = "Une version de ce devis est déjà en cours de modification."
_FRANCHISE = "TVA non applicable en franchise en base (art. 293 B du CGI) : taux à 0."
_TAUX_ABSENT = "Précisez le taux de TVA (aucun taux par défaut dans le profil de l'entreprise)."


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


@asynccontextmanager
async def _regles_de_la_base() -> AsyncIterator[None]:
    """Refus d'un trigger du MPD (check_violation, RAISE) ou version en cours en double :
    409 avec le message de la base. La transaction est annulée par la dépendance."""
    try:
        yield
    except DBAPIError as exc:
        etat = sqlstate(exc)
        if etat == UNIQUE_VIOLATION and "uq_devis_version_en_cours" in str(exc.orig):
            raise _http(status.HTTP_409_CONFLICT, _VERSION_EN_COURS) from None
        if etat in (CHECK_VIOLATION, "P0001"):
            raise _http(status.HTTP_409_CONFLICT, message_pg(exc)) from None
        raise


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------


def _remise(type_: str | None, valeur: Decimal | None) -> Remise | None:
    montant = valeur if valeur is not None else Decimal(0)
    if type_ == "POURCENTAGE":
        return Remise("POURCENTAGE", montant)
    if type_ == "MONTANT":
        return Remise("MONTANT", montant)
    return None  # ck_ligne_remise / ck_devis_remise : aucun autre type en base


def _remise_out(remise: Remise | None) -> RemiseOut | None:
    return None if remise is None else RemiseOut(type=remise.type, valeur=remise.valeur)


def _ligne_a_calculer(ligne: RowMapping) -> LigneACalculer:
    return LigneACalculer(
        quantite=ligne["quantite"],
        prix_unitaire_ht=ligne["prix_unitaire_ht"],
        taux_tva=ligne["taux_tva"],
        remise=_remise(ligne["remise_ligne_type"], ligne["remise_ligne_valeur"]),
    )


def _ligne_out(ligne: RowMapping) -> LigneOut:
    return LigneOut.model_validate(
        {
            **ligne,
            "remise": _remise_out(
                _remise(ligne["remise_ligne_type"], ligne["remise_ligne_valeur"])
            ),
        }
    )


async def _blocages(s: AsyncSession, devis: RowMapping, lignes: list[RowMapping]) -> list[str]:
    """Ce qui empêche la validation, annoncé à l'avance (mêmes contrôles que trg_devis_garde)."""
    if devis["statut"] not in MODIFIABLES or devis["archive_le"] is not None:
        return []
    entreprise = await m1.entreprise_courante(s)
    blocages: list[str] = []
    if not entreprise.abonnement_actif:
        blocages.append("Abonnement suspendu : contactez Rudder pour le réactiver.")
    if not entreprise.profil_complet:
        blocages.append("Complétez le profil de l'entreprise (mentions légales obligatoires).")
    client = (
        None if devis["client_id"] is None else await m4.trouver_client_actif(s, devis["client_id"])
    )
    if devis["client_id"] is None:
        blocages.append("Choisissez un client.")
    elif client is None:
        blocages.append("Le client de ce devis est désactivé : choisissez-en un autre.")
    else:
        if not (client.adresse_facturation or "").strip():
            blocages.append("Ajoutez l'adresse de facturation du client.")
        if (
            client.type_client == "PARTICULIER"
            and not (entreprise.mediateur_consommation or "").strip()
        ):
            blocages.append(
                "Client particulier : ajoutez le médiateur de la consommation au profil "
                "de l'entreprise."
            )
        penalites = devis["penalites_retard"] or entreprise.penalites_retard_defaut
        if client.type_client == "PRO" and not (penalites or "").strip():
            blocages.append(
                "Client professionnel : indiquez les pénalités de retard et l'indemnité de 40 €."
            )
    if not lignes:
        blocages.append("Ajoutez au moins une ligne.")
    a_renseigner = sum(1 for ligne in lignes if ligne["prix_a_renseigner"])
    if a_renseigner:
        blocages.append(f"{a_renseigner} prix « À renseigner » à compléter (RG_02).")
    if entreprise.regime_tva == "FRANCHISE_BASE" and any(lg["taux_tva"] != 0 for lg in lignes):
        blocages.append(_FRANCHISE)
    return blocages


async def _detail(s: AsyncSession, devis: RowMapping) -> DevisDetail:
    lignes = await repo.lignes(s, devis["id"])
    remise_globale = _remise(devis["remise_globale_type"], devis["remise_globale_valeur"])
    # Recalcul en lecture : sous-total et montant de remise ne sont pas stockés. Le moteur
    # étant déterministe, il redonne exactement les totaux enregistrés.
    totaux = calculer([_ligne_a_calculer(lg) for lg in lignes], remise_globale)
    return DevisDetail.model_validate(
        {
            **devis,
            "remise_globale": _remise_out(remise_globale),
            "sous_total_ht": totaux.sous_total_ht,
            "remise_globale_ht": totaux.remise_globale_ht,
            "lignes": [_ligne_out(lg) for lg in lignes],
            "totaux_tva": [
                TotalTvaOut.model_validate(t) for t in await repo.totaux_tva(s, devis["id"])
            ],
            "versions": [
                VersionOut.model_validate(v) for v in await repo.versions(s, devis["dossier_id"])
            ],
            "avenants": [
                DevisResume.model_validate(av) for av in await repo.avenants(s, devis["id"])
            ],
            "blocages_validation": await _blocages(s, devis, lignes),
            "notes": [
                NoteOut(id=n.id, texte=n.texte, created_at=n.created_at)
                for n in await m4.notes_du_devis(s, devis["id"])
            ],
        }
    )


async def _lire(s: AsyncSession, devis_id: UUID, *, verrouiller: bool = False) -> RowMapping:
    devis = await repo.lire(s, devis_id, verrouiller=verrouiller)
    if devis is None:  # inexistant ou d'une autre entreprise (RLS) : même réponse
        raise _http(status.HTTP_404_NOT_FOUND, _DEVIS_INTROUVABLE)
    return devis


async def _modifiable(s: AsyncSession, devis_id: UUID) -> RowMapping:
    """Devis verrouillé (FOR UPDATE) et encore modifiable, sinon 404 / 409."""
    devis = await _lire(s, devis_id, verrouiller=True)
    if devis["archive_le"] is not None:
        raise _http(status.HTTP_409_CONFLICT, _ARCHIVE)
    if devis["statut"] not in MODIFIABLES:
        raise _http(status.HTTP_409_CONFLICT, _FIGE)
    return devis


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    statut: Statut | None,
    client_id: UUID | None,
    archives: bool,
    decalage: int,
) -> list[DevisResume]:
    lignes = await repo.lister(
        s,
        q=q.strip() if q and q.strip() else None,
        statut=statut,
        client_id=client_id,
        archives=archives,
        decalage=decalage,
    )
    return [DevisResume.model_validate(lg) for lg in lignes]


async def compteurs(s: AsyncSession) -> CompteursDevis:
    totaux = await repo.compteurs(s)
    dernier = await repo.dernier_devis_sans_prix(s) if totaux["prix_a_renseigner"] else None
    acceptes = int(totaux["devis_acceptes"])
    refuses = int(totaux["devis_refuses"])
    reponses = acceptes + refuses
    taux = (
        (Decimal(acceptes) * Decimal(100) / Decimal(reponses)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        if reponses > 0
        else None
    )
    chiffre = Decimal(totaux["chiffre_du_mois_ttc"]).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return CompteursDevis(
        a_valider=totaux["a_valider"],
        prix_a_renseigner=totaux["prix_a_renseigner"],
        devis_prix_a_renseigner=totaux["devis_prix_a_renseigner"],
        dernier_sans_prix=DevisSansPrix.model_validate(dernier) if dernier else None,
        chiffre_du_mois_ttc=chiffre,
        devis_du_mois=int(totaux["devis_du_mois"]),
        dossiers_en_cours=int(totaux["dossiers_en_cours"]),
        devis_acceptes=acceptes,
        devis_refuses=refuses,
        taux_acceptation=taux,
    )


async def lire(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    return await _detail(s, await _lire(s, devis_id))


# ---------------------------------------------------------------------------
# Totaux (RG_03)
# ---------------------------------------------------------------------------


async def _recalculer(s: AsyncSession, devis_id: UUID) -> None:
    """Totaux de lignes, ventilation TVA et totaux du devis, recalculés depuis la base."""
    devis = await _lire(s, devis_id)
    lignes = await repo.lignes(s, devis_id)
    try:
        totaux = calculer(
            [_ligne_a_calculer(lg) for lg in lignes],
            _remise(devis["remise_globale_type"], devis["remise_globale_valeur"]),
        )
    except CalculImpossible as exc:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    await repo.ecrire_totaux(s, devis_id, [lg["id"] for lg in lignes], totaux)
    # Calcul déterministe de l'acompte TTC (RG_03, Decimal ROUND_HALF_UP).
    pct: Decimal | None = devis["acompte_pourcentage"]
    if pct is not None and pct > 0:
        montant_acompte = (totaux.total_ttc * pct / Decimal(100)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        await repo.modifier(s, devis_id, {"montant_acompte_ttc": montant_acompte})
    elif devis["montant_acompte_ttc"] is not None:
        await repo.modifier(s, devis_id, {"montant_acompte_ttc": None})


# ---------------------------------------------------------------------------
# Client et chantier (contrat m4)
# ---------------------------------------------------------------------------


async def _verifier_client(s: AsyncSession, client_id: UUID) -> None:
    if await m4.trouver_client_actif(s, client_id) is None:
        raise _http(status.HTTP_404_NOT_FOUND, _CLIENT_INTROUVABLE)


async def _verifier_chantier(s: AsyncSession, chantier_id: UUID, client_id: UUID | None) -> None:
    """Chantier actif ET rattaché au client du devis (sinon 404, comme un chantier absent)."""
    chantier = await m4.trouver_chantier_actif(s, chantier_id)
    if chantier is None or chantier.client_id != client_id:
        raise _http(status.HTTP_404_NOT_FOUND, _CHANTIER_INTROUVABLE)


async def _verifier_rattachement(
    s: AsyncSession, client_id: UUID | None, chantier_id: UUID | None
) -> None:
    if client_id is not None:
        await _verifier_client(s, client_id)
    if chantier_id is not None:
        await _verifier_chantier(s, chantier_id, client_id)


# ---------------------------------------------------------------------------
# Lignes
# ---------------------------------------------------------------------------


def _champs_remise(remise: RemiseIn | None) -> dict[str, Any]:
    return {
        "remise_ligne_type": remise.type if remise else None,
        "remise_ligne_valeur": remise.valeur if remise else None,
    }


async def _taux(s: AsyncSession, demande: Decimal | None) -> Decimal:
    """Taux de la ligne : celui demandé, sinon celui de l'entreprise ; 0 en franchise."""
    entreprise = await m1.entreprise_courante(s)
    if entreprise.regime_tva == "FRANCHISE_BASE":
        if demande is not None and demande != 0:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, _FRANCHISE)
        return Decimal(0)
    if demande is not None:
        return demande
    if entreprise.taux_tva_defaut is None:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, _TAUX_ABSENT)
    return entreprise.taux_tva_defaut


async def _champs_nouvelle_ligne(s: AsyncSession, data: LigneCreate) -> dict[str, Any]:
    champs: dict[str, Any] = {
        "quantite": data.quantite,
        "taux_tva": await _taux(s, data.taux_tva),
        **_champs_remise(data.remise),
    }
    if data.prestation_id is not None:
        prestation = await m3.trouver_prestation_active(s, data.prestation_id)
        if prestation is None:
            raise _http(status.HTTP_404_NOT_FOUND, _PRESTATION_INTROUVABLE)
        # US-24 : la ligne recopie la prestation ; un changement ultérieur du catalogue
        # ne touche pas le devis.
        prix = prestation.prix_unitaire_ht
        champs |= {
            "prestation_catalogue_id": prestation.id,
            "designation": prestation.designation,
            "type_ligne": prestation.type_ligne,
            "unite": prestation.unite,
        }
    else:
        prix = data.prix_unitaire_ht
        champs |= {
            "prestation_catalogue_id": None,
            "designation": data.designation,
            "type_ligne": data.type_ligne,
            "unite": data.unite,
        }
    # RG_02 : sans prix, la ligne est « À renseigner » ; aucun prix n'est inventé.
    return champs | {"prix_unitaire_ht": prix, "prix_a_renseigner": prix is None}


async def ajouter_ligne(s: AsyncSession, devis_id: UUID, data: LigneCreate) -> DevisDetail:
    await _modifiable(s, devis_id)
    async with _regles_de_la_base():
        await repo.inserer_ligne(s, devis_id, await _champs_nouvelle_ligne(s, data))
    await _recalculer(s, devis_id)
    return await lire(s, devis_id)


async def modifier_ligne(
    s: AsyncSession, devis_id: UUID, ligne_id: UUID, data: LigneUpdate
) -> DevisDetail:
    await _modifiable(s, devis_id)
    demandes = data.model_dump(exclude_unset=True, exclude={"remise", "taux_tva", "verifiee"})
    if data.verifiee:  # E10 bis : l'artisan a vérifié la ligne signalée par l'IA (DEC-051)
        demandes["faible_confiance_ia"] = False
    if "prix_unitaire_ht" in demandes:  # US-17 : saisir le prix, ou le retirer (RG_02)
        demandes["prix_a_renseigner"] = demandes["prix_unitaire_ht"] is None
    if "remise" in data.model_fields_set:
        demandes |= _champs_remise(data.remise)
    if "taux_tva" in data.model_fields_set:
        demandes["taux_tva"] = await _taux(s, data.taux_tva)
    if demandes:
        async with _regles_de_la_base():
            trouvee = await repo.modifier_ligne(s, devis_id, ligne_id, demandes)
        if not trouvee:
            raise _http(status.HTTP_404_NOT_FOUND, _LIGNE_INTROUVABLE)
        await _recalculer(s, devis_id)
    elif not any(lg["id"] == ligne_id for lg in await repo.lignes(s, devis_id)):
        raise _http(status.HTTP_404_NOT_FOUND, _LIGNE_INTROUVABLE)
    return await lire(s, devis_id)


async def supprimer_ligne(s: AsyncSession, devis_id: UUID, ligne_id: UUID) -> DevisDetail:
    await _modifiable(s, devis_id)
    async with _regles_de_la_base():
        trouvee = await repo.supprimer_ligne(s, devis_id, ligne_id)
    if not trouvee:
        raise _http(status.HTTP_404_NOT_FOUND, _LIGNE_INTROUVABLE)
    await _recalculer(s, devis_id)
    return await lire(s, devis_id)


def _est_type_ligne(valeur: str) -> TypeGuard[TypeLigne]:
    return valeur in get_args(TypeLigne)


def _est_unite(valeur: str) -> TypeGuard[Unite]:
    return valeur in get_args(Unite)


async def ajouter_au_catalogue(s: AsyncSession, devis_id: UUID, ligne_id: UUID) -> DevisDetail:
    """US-17 : la ligne saisie devient une prestation du catalogue (via le contrat m3) et
    lui est rattachée. Le prix est repris tel quel, y compris absent (RG_02)."""
    await _modifiable(s, devis_id)
    ligne = next((lg for lg in await repo.lignes(s, devis_id) if lg["id"] == ligne_id), None)
    if ligne is None:
        raise _http(status.HTTP_404_NOT_FOUND, _LIGNE_INTROUVABLE)
    if ligne["prestation_catalogue_id"] is not None:
        raise _http(status.HTTP_409_CONFLICT, "Cette ligne vient déjà du catalogue.")
    type_ligne, unite = ligne["type_ligne"], ligne["unite"]
    # Toujours vrai : ck_ligne_type et ck_ligne_unite reprennent les listes du catalogue.
    if not (_est_type_ligne(type_ligne) and _est_unite(unite)):
        raise RuntimeError(f"Type ou unité hors catalogue : {type_ligne}, {unite}")
    prestation = await m3.ajouter_prestation(
        s,
        designation=ligne["designation"],
        type_ligne=type_ligne,
        unite=unite,
        prix_unitaire_ht=ligne["prix_unitaire_ht"],
    )
    async with _regles_de_la_base():
        await repo.modifier_ligne(s, devis_id, ligne_id, {"prestation_catalogue_id": prestation.id})
    return await lire(s, devis_id)


# ---------------------------------------------------------------------------
# Devis
# ---------------------------------------------------------------------------


def _champs_remise_globale(remise: RemiseIn | None) -> dict[str, Any]:
    return {
        "remise_globale_type": remise.type if remise else None,
        "remise_globale_valeur": remise.valeur if remise else None,
    }


async def creer(s: AsyncSession, data: DevisCreate) -> DevisDetail:
    """US-16 : brouillon créé à la main, avec ou sans client et lignes (tout ou rien)."""
    await _verifier_rattachement(s, data.client_id, data.chantier_id)
    devis_id = await repo.creer(
        s,
        {
            "mode_creation": "MANUEL",
            "client_id": data.client_id,
            "chantier_id": data.chantier_id,
            "objet": data.objet,
        },
    )
    for ligne in data.lignes:
        await repo.inserer_ligne(s, devis_id, await _champs_nouvelle_ligne(s, ligne))
    await _recalculer(s, devis_id)
    return await lire(s, devis_id)


async def creer_depuis_demande(
    s: AsyncSession,
    *,
    demande_source_id: UUID,
    mode_creation: Literal["VOCAL", "ECRIT"],
    objet: str | None,
    lignes: Sequence[tuple[LigneCreate, bool]],
    client_id: UUID | None = None,
) -> UUID:
    """Brouillon issu de l'IA (m2), passé en A_VALIDER en fin d'extraction : l'artisan le
    relit et le valide lui-même (RG_01). Mêmes règles qu'une ligne saisie à la main : prix
    recopié du catalogue, sinon « À renseigner » (RG_02) ; totaux calculés ici (RG_03).
    Chaque ligne porte son indicateur de faible confiance (US-13). `client_id` : client
    existant reconnu à son nom exact (DEC-049), revérifié ici comme une saisie (US-15)."""
    if client_id is not None:
        await _verifier_client(s, client_id)
    devis_id = await repo.creer(
        s,
        {
            "mode_creation": mode_creation,
            "demande_source_id": demande_source_id,
            "objet": objet,
            "client_id": client_id,
        },
    )
    for ligne, faible_confiance in lignes:
        champs = await _champs_nouvelle_ligne(s, ligne)
        await repo.inserer_ligne(s, devis_id, champs | {"faible_confiance_ia": faible_confiance})
    await _recalculer(s, devis_id)
    async with _regles_de_la_base():
        await repo.changer_statut(s, devis_id, "A_VALIDER")
    return devis_id


async def modifier(s: AsyncSession, devis_id: UUID, data: DevisUpdate) -> DevisDetail:
    devis = await _modifiable(s, devis_id)
    champs = data.model_dump(exclude_unset=True, exclude={"remise_globale"})
    if "remise_globale" in data.model_fields_set:
        champs |= _champs_remise_globale(data.remise_globale)
    client_id = champs.get("client_id", devis["client_id"])
    client_change = client_id != devis["client_id"]
    if client_change and "chantier_id" not in champs:
        champs["chantier_id"] = None  # le chantier suit son client
    chantier_id = champs.get("chantier_id", devis["chantier_id"])
    if chantier_id is not None and client_id is None:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un chantier ne se choisit qu'avec son client"
        )
    if client_change and client_id is not None:
        await _verifier_client(s, client_id)
    if chantier_id is not None and (client_change or chantier_id != devis["chantier_id"]):
        await _verifier_chantier(s, chantier_id, client_id)
    if champs:
        async with _regles_de_la_base():
            await repo.modifier(s, devis_id, champs)
        if {"remise_globale", "acompte_pourcentage"} & data.model_fields_set:
            await _recalculer(s, devis_id)
    return await lire(s, devis_id)


async def supprimer(s: AsyncSession, devis_id: UUID) -> None:
    """US-20 : seul un devis non validé se supprime ; un devis validé s'archive."""
    devis = await _lire(s, devis_id)
    if devis["statut"] not in MODIFIABLES:
        raise _http(
            status.HTTP_409_CONFLICT,
            "Un devis validé ne se supprime pas : archivez-le (traçabilité).",
        )
    async with _regles_de_la_base():
        await repo.supprimer(s, devis_id)


async def dupliquer(s: AsyncSession, devis_id: UUID, data: DupliquerIn) -> DevisDetail:
    """US-19 : copie dans un NOUVEAU dossier (numérotation indépendante), en brouillon."""
    source = await _lire(s, devis_id)
    await _verifier_rattachement(s, data.client_id, data.chantier_id)
    nouveau = await repo.creer(
        s,
        {
            "mode_creation": "DUPLICATION",
            "client_id": data.client_id,
            "chantier_id": data.chantier_id,
            **{
                cle: source[cle]
                for cle in (
                    "objet",
                    "duree_validite_jours",
                    "delai_intervention",
                    "conditions_paiement",
                    "penalites_retard",
                    "mention_dechets",
                    "remise_globale_type",
                    "remise_globale_valeur",
                )
            },
        },
    )
    entreprise = await m1.entreprise_courante(s)
    for ligne in await repo.lignes(s, devis_id):
        champs = {cle: ligne[cle] for cle in repo.COLONNES_COPIEES}
        if entreprise.regime_tva == "FRANCHISE_BASE":
            champs["taux_tva"] = Decimal(0)  # régime changé depuis : pas de TVA
        await repo.inserer_ligne(s, nouveau, champs)
    await _recalculer(s, nouveau)
    return await lire(s, nouveau)


# ---------------------------------------------------------------------------
# Cycle de vie (RG_01, RG_04, RG_05, US-14, US-18, US-20)
# ---------------------------------------------------------------------------


async def soumettre(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    """BROUILLON -> A_VALIDER : prêt pour la relecture finale."""
    devis = await _modifiable(s, devis_id)
    if devis["statut"] == "BROUILLON":
        async with _regles_de_la_base():
            await repo.changer_statut(s, devis_id, "A_VALIDER")
    return await lire(s, devis_id)


async def remettre_en_brouillon(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    devis = await _modifiable(s, devis_id)
    if devis["statut"] == "A_VALIDER":
        async with _regles_de_la_base():
            await repo.changer_statut(s, devis_id, "BROUILLON")
    return await lire(s, devis_id)


async def valider(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    """RG_01 : validation explicite par l'artisan, jamais automatique.

    Depuis BROUILLON ou A_VALIDER. Numéro sans trou attribué par `valider_devis()` (RG_04),
    dans la même transaction : un refus n'en consomme aucun.
    """
    devis = await _modifiable(s, devis_id)
    blocages = await _blocages(s, devis, await repo.lignes(s, devis_id))
    if blocages:
        detail = (
            blocages[0] if len(blocages) == 1 else "Validation impossible : " + " ".join(blocages)
        )
        raise _http(status.HTTP_409_CONFLICT, detail)
    async with _regles_de_la_base():
        if devis["statut"] == "BROUILLON":
            await repo.changer_statut(s, devis_id, "A_VALIDER")
        await repo.valider(s, devis_id)
    return await lire(s, devis_id)


async def nouvelle_version(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    """RG_05 : un devis validé, envoyé ou refusé ne change jamais ; on crée la version
    suivante, en brouillon, dans le même dossier."""
    devis = await _lire(s, devis_id, verrouiller=True)
    if devis["statut"] not in ("VALIDE", "ENVOYE", "REFUSE"):
        raise _http(
            status.HTTP_409_CONFLICT,
            "Seul un devis validé, envoyé ou refusé reçoit une nouvelle version.",
        )
    async with _regles_de_la_base():
        nouveau = await repo.nouvelle_version(s, devis_id)
    return await lire(s, nouveau)


async def _reponse_client(
    s: AsyncSession, devis_id: UUID, statut: Statut, *, motif: str | None = None
) -> DevisDetail:
    """US-18 : passage manuel d'un devis ENVOYE à ACCEPTE ou REFUSE."""
    devis = await _lire(s, devis_id, verrouiller=True)
    if devis["archive_le"] is not None:
        raise _http(status.HTTP_409_CONFLICT, _ARCHIVE)
    if devis["statut"] != "ENVOYE":
        raise _http(
            status.HTTP_409_CONFLICT,
            "Seul un devis envoyé peut être marqué accepté ou refusé.",
        )
    motif_propre = motif.strip() if motif and motif.strip() else None
    async with _regles_de_la_base():
        await repo.changer_statut(s, devis_id, statut, motif_refus=motif_propre)
    return await lire(s, devis_id)


async def accepter(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    return await _reponse_client(s, devis_id, "ACCEPTE")


async def refuser(s: AsyncSession, devis_id: UUID, *, motif: str | None = None) -> DevisDetail:
    return await _reponse_client(s, devis_id, "REFUSE", motif=motif)


async def archiver(s: AsyncSession, devis_id: UUID) -> DevisDetail:
    """US-20 : rangé hors de la liste ; définitif (un devis archivé ne se modifie plus)."""
    devis = await _lire(s, devis_id, verrouiller=True)
    if devis["archive_le"] is not None:
        raise _http(status.HTTP_409_CONFLICT, "Ce devis est déjà archivé.")
    async with _regles_de_la_base():
        await repo.archiver(s, devis_id)
    return await lire(s, devis_id)


async def creer_avenant(
    s: AsyncSession, devis_id: UUID, data: AvenantCreate
) -> DevisDetail:
    """US-22 : crée un avenant en brouillon rattaché à un devis principal validé/envoyé/accepté."""
    principal = await _lire(s, devis_id)
    if principal["archive_le"] is not None:
        raise _http(status.HTTP_409_CONFLICT, _ARCHIVE)
    if principal["type_devis"] != "STANDARD":
        raise _http(
            status.HTTP_409_CONFLICT,
            "Un avenant ne peut être créé que depuis un devis principal.",
        )
    if principal["statut"] not in ("VALIDE", "ENVOYE", "ACCEPTE"):
        raise _http(
            status.HTTP_409_CONFLICT,
            "Le devis principal doit être validé, envoyé ou accepté avant de créer un avenant.",
        )
    numero_principal = principal["numero"] or principal["numero_dossier"] or ""
    objet_defaut = (
        f"Avenant — {principal['objet']}"
        if principal["objet"]
        else f"Avenant au devis {numero_principal}".strip()
    )
    objet_final = (data.objet or objet_defaut)[:255]
    nouveau = await repo.creer(
        s,
        {
            "type_devis": "AVENANT",
            "devis_principal_id": devis_id,
            "mode_creation": "MANUEL",
            "client_id": principal["client_id"],
            "chantier_id": principal["chantier_id"],
            "objet": objet_final,
            "duree_validite_jours": principal["duree_validite_jours"],
            "delai_intervention": principal["delai_intervention"],
            "conditions_paiement": principal["conditions_paiement"],
            "penalites_retard": principal["penalites_retard"],
            "mention_dechets": principal["mention_dechets"],
        },
    )
    return await lire(s, nouveau)


async def configurer_relances(
    s: AsyncSession, devis_id: UUID, data: DevisRelancesUpdate
) -> DevisDetail:
    """US-37 : active/désactive ou personnalise les délais de relance pour un devis (E14 bis)."""
    devis = await _lire(s, devis_id, verrouiller=True)
    if devis["archive_le"] is not None:
        raise _http(status.HTTP_409_CONFLICT, _ARCHIVE)
    champs = data.model_dump(exclude_unset=True)
    if champs:
        await repo.modifier_relances(s, devis_id, champs)
    return await lire(s, devis_id)


async def suggestions_oublis(s: AsyncSession, devis_id: UUID) -> list[SuggestionOubliOut]:
    """US-21 : suggestions de postes souvent oubliés sur ce chantier (RG_02 strict)."""
    devis = await _lire(s, devis_id)
    if devis["statut"] not in MODIFIABLES or devis["archive_le"] is not None:
        return []
    lignes = await repo.lignes(s, devis_id)
    catalogue = await m3.contexte_extraction(s)
    suggestions = await m2.suggerer_oublis_devis(
        objet=devis["objet"],
        lignes_existantes=[str(lg["designation"]) for lg in lignes],
        catalogue=catalogue,
    )
    refs = [sg.reference_catalogue for sg in suggestions if sg.reference_catalogue]
    rapproches = await m3.rapprocher(s, refs) if refs else {}
    sorties: list[SuggestionOubliOut] = []
    for sg in suggestions:
        pid = rapproches.get(sg.reference_catalogue) if sg.reference_catalogue else None
        prest = await m3.trouver_prestation_active(s, pid) if pid else None
        sorties.append(
            SuggestionOubliOut(
                designation=prest.designation if prest else sg.designation,
                type_ligne=sg.type_ligne,
                unite=sg.unite,
                raison=sg.raison,
                prestation_id=prest.id if prest else None,
                prix_unitaire_ht=prest.prix_unitaire_ht if prest else None,
            )
        )
    return sorties
