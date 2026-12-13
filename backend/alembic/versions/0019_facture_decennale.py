"""Assurance décennale figée dans le `snapshot_legal` des factures (RG_07, DEC-067).

`emettre_facture` fige désormais les mêmes champs d'assurance décennale que `valider_devis`.
La fonction est relue depuis la migration 0018 (figée) : seules ces clés sont ajoutées, et le
retour arrière rétablit exactement la version 0018. Les droits sont conservés par
`CREATE OR REPLACE`. Les factures déjà émises restent inchangées (RG_05).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-11
"""

import re
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MIGRATION_0018 = Path(__file__).resolve().with_name("0018_v2_facturation_abonnement.py")

_CIBLE = "             'mediateur_consommation', v_ent.mediateur_consommation),\n"
_REMPLACEMENT = """\
             'mediateur_consommation', v_ent.mediateur_consommation,
             'soumis_decennale', v_ent.soumis_decennale,
             'decennale_assureur', v_ent.decennale_assureur,
             'decennale_assureur_adresse', v_ent.decennale_assureur_adresse,
             'decennale_numero', v_ent.decennale_numero,
             'decennale_zone', v_ent.decennale_zone,
             'decennale_date_validite', v_ent.decennale_date_validite),
"""


def _emettre_facture_0018() -> str:
    trouve = re.search(
        r"^CREATE OR REPLACE FUNCTION emettre_facture\(.*?^END \$\$;",
        _MIGRATION_0018.read_text(encoding="utf-8"),
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"emettre_facture introuvable dans {_MIGRATION_0018.name}")
    return trouve.group(0)


def _emettre_facture_0019() -> str:
    origine = _emettre_facture_0018()
    if origine.count(_CIBLE) != 1:
        raise RuntimeError("Bloc entreprise introuvable dans emettre_facture (0018)")
    return origine.replace(_CIBLE, _REMPLACEMENT)


def upgrade() -> None:
    op.execute(_emettre_facture_0019())


def downgrade() -> None:
    op.execute(_emettre_facture_0018())
