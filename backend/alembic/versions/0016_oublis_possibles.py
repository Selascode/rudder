# ruff: noqa: E501  (script SQL embarqué)
"""Suggestions d'oublis possibles IA sur un devis brouillon (US-21 promu en V1) — m5_devis.

Ajoute la colonne `oublis_possibles jsonb NOT NULL DEFAULT '[]'::jsonb` sur `devis`
(tableau JSON de suggestions sans prix, RG_02). `backoffice_user` n'ayant qu'un
`GRANT SELECT` explicite par colonne sur `devis` (migration 0010), cette colonne reste
automatiquement illisible par le back-office.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE devis
          ADD COLUMN oublis_possibles jsonb NOT NULL DEFAULT '[]'::jsonb,
          ADD CONSTRAINT ck_devis_oublis_array CHECK (jsonb_typeof(oublis_possibles) = 'array')
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE devis DROP CONSTRAINT IF EXISTS ck_devis_oublis_array")
    op.execute("ALTER TABLE devis DROP COLUMN IF EXISTS oublis_possibles")
