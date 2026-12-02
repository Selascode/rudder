"""Contrat public de m3_catalogue : SEULE interface que les autres modules (m5) utilisent.

Lecture uniquement : aucun autre module n'écrit dans `prestation_catalogue`. Les objets
rendus sont des dataclasses immuables, jamais des lignes SQL ni des modèles de l'API.
"""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m3_catalogue import repository as repo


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
