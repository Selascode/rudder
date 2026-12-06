# ruff: noqa: E501  (script SQL embarqué)
"""Motif de refus client sur un devis (US-32, E15 bis) — m5_devis.

Ajoute la colonne nullable `motif_refus` sur `devis` (uniquement autorisée lorsque
`statut = 'REFUSE'`, 1 000 caractères au plus). `backoffice_user` ne dispose que d'un
`GRANT SELECT` explicite par colonne sur `devis` (migration 0010) : `motif_refus` reste
automatiquement illisible par le back-office.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE devis
          ADD COLUMN motif_refus text,
          ADD CONSTRAINT ck_devis_motif_refus CHECK (
            motif_refus IS NULL
            OR (statut = 'REFUSE' AND btrim(motif_refus) <> '' AND length(motif_refus) <= 1000)
          )
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE devis DROP CONSTRAINT IF EXISTS ck_devis_motif_refus")
    op.execute("ALTER TABLE devis DROP COLUMN IF EXISTS motif_refus")
