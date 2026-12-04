"""Contrat public de m3_catalogue : SEULE interface que les autres modules (m2, m5) utilisent.

Aucun autre module n'écrit dans `prestation_catalogue` : les écritures offertes,
`ajouter_prestation` (US-17) et `importer_catalogue` (back-office, US-47), passent par le
service de m3 et ses règles (doublon, prix en texte, RG_02).
Les objets rendus sont des dataclasses immuables, jamais des lignes SQL ni des modèles de
l'API.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m3_catalogue import repository as repo
from app.modules.m3_catalogue import service
from app.modules.m3_catalogue.schemas import PrestationCreate, ResultatImport, TypeLigne, Unite


@dataclass(frozen=True, slots=True)
class PrestationCatalogue:
    id: UUID
    designation: str
    type_ligne: str
    unite: str
    prix_unitaire_ht: Decimal | None  # None : prix à renseigner (RG_02), jamais inventé
    prix_a_confirmer: bool


async def trouver_prestation_active(
    s: AsyncSession, prestation_id: UUID
) -> PrestationCatalogue | None:
    """Prestation ACTIVE de l'entreprise courante (contexte tenant de `s`), sinon None.

    Une prestation désactivée ou d'une autre entreprise (RLS) n'est pas ajoutable à un devis.
    """
    ligne = await repo.lire(s, prestation_id)
    if ligne is None or not ligne["actif"]:
        return None
    return PrestationCatalogue(
        id=ligne["id"],
        designation=ligne["designation"],
        type_ligne=ligne["type_ligne"],
        unite=ligne["unite"],
        prix_unitaire_ht=ligne["prix_unitaire_ht"],
        prix_a_confirmer=ligne["prix_a_confirmer"],
    )


async def ajouter_prestation(
    s: AsyncSession,
    *,
    designation: str,
    type_ligne: TypeLigne,
    unite: Unite,
    prix_unitaire_ht: Decimal | None,
) -> PrestationCatalogue:
    """Ajout au catalogue « en 1 clic » depuis une ligne de devis (US-17).

    Mêmes règles qu'une création depuis le catalogue : 409 si une prestation active porte
    déjà cette désignation ; prix absent => « à renseigner » (RG_02).
    """
    cree = await service.creer(
        s,
        PrestationCreate(
            designation=designation,
            type_ligne=type_ligne,
            unite=unite,
            prix_unitaire_ht=prix_unitaire_ht,
        ),
    )
    return PrestationCatalogue(
        id=cree.id,
        designation=cree.designation,
        type_ligne=cree.type_ligne,
        unite=cree.unite,
        prix_unitaire_ht=cree.prix_unitaire_ht,
        prix_a_confirmer=cree.prix_a_confirmer,
    )


@dataclass(frozen=True, slots=True)
class EntreeCatalogue:
    """Prestation active telle que l'IA la voit pour l'extraction : jamais de prix (RG_02)."""

    designation: str
    type_ligne: str
    unite: str
    alias: tuple[str, ...]


async def contexte_extraction(s: AsyncSession) -> tuple[EntreeCatalogue, ...]:
    """Catalogue actif de l'entreprise courante (désignations et alias US-27), sans prix."""
    return tuple(
        EntreeCatalogue(
            designation=ligne["designation"],
            type_ligne=ligne["type_ligne"],
            unite=ligne["unite"],
            alias=tuple(ligne["alias"]),
        )
        for ligne in await repo.contexte_extraction(s)
    )


async def rapprocher(s: AsyncSession, references: Sequence[str]) -> dict[str, UUID]:
    """Rapprochement déterministe (RG_02) : référence citée par l'IA -> prestation active
    dont la désignation ou un alias lui est identique (casse, accents et espaces ignorés).
    Une référence inconnue ou ambiguë (plusieurs prestations) est absente du résultat."""
    return await repo.rapprocher(s, sorted(set(references)))


async def importer_catalogue(s: AsyncSession, contenu: bytes) -> ResultatImport:
    """Catalogue de départ d'un pilote, importé par l'équipe (US-47) : même lecture et mêmes
    règles que `POST /catalogue/import-csv` (US-23). L'entreprise visée est celle du
    contexte de la transaction (`backoffice_transaction(entreprise_id)`)."""
    return await service.importer_csv(s, contenu)


async def nombre_prestations(s: AsyncSession, entreprise_id: UUID) -> int:
    """Prestations actives d'un pilote (fiche du back-office, US-47) : un nombre, jamais le
    contenu. Filtre explicite : la politique ``backoffice_access`` ne cloisonne pas."""
    nombre = await s.scalar(
        text("SELECT count(*) FROM prestation_catalogue WHERE entreprise_id = :e AND actif"),
        {"e": entreprise_id},
    )
    return int(nombre or 0)
