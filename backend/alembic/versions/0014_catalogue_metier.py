# ruff: noqa: E501  (script SQL embarqué)
"""Catalogue par métier (US-26) et indexation des alias vocaux (US-27) — m3_catalogue.

1. Colonne nullable `metier` sur `prestation_catalogue` (contrainte `ck_cat_metier` sur les
   codes métier BTP connus) + index partiel sur `(entreprise_id, metier) WHERE actif AND
   metier IS NOT NULL` pour le filtrage E17 et le regroupement E16.
2. Index `ix_alias_prestation_id` sur `alias_prestation(prestation_id)` pour l'agrégation
   des alias vocaux à la lecture des prestations (US-27).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE prestation_catalogue
          ADD COLUMN metier varchar(40),
          ADD CONSTRAINT ck_cat_metier CHECK (
            metier IS NULL OR metier IN (
              'PLOMBERIE', 'ELECTRICITE', 'PEINTURE', 'MACONNERIE',
              'CARRELAGE', 'MENUISERIE', 'PLATRERIE', 'AUTRE'
            )
          )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_cat_metier_actif
          ON prestation_catalogue (entreprise_id, metier)
          WHERE actif AND metier IS NOT NULL
        """
    )
    op.execute("CREATE INDEX ix_alias_prestation_id ON alias_prestation (prestation_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_alias_prestation_id")
    op.execute("DROP INDEX IF EXISTS ix_cat_metier_actif")
    op.execute("ALTER TABLE prestation_catalogue DROP CONSTRAINT IF EXISTS ck_cat_metier")
    op.execute("ALTER TABLE prestation_catalogue DROP COLUMN IF EXISTS metier")
