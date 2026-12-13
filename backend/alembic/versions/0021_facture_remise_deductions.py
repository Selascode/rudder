# ruff: noqa: E501  (script SQL embarqué)
"""Factures : remise globale du devis et acomptes déduits du solde (DEC-070).

* `facture.remise_globale_*` : remise reprise du devis, figée à l'émission (RG_05) ;
* `ligne_facture.facture_deduite_id` : ligne négative qui déduit une facture déjà émise, avec la
  TVA exacte de celle-ci (`tva_deduite`), qu'un recalcul `montant × taux` ne redonne pas toujours ;
* `trg_facture_immuable` est relue depuis la migration 0018 (figée), comme dans la 0019.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-13
"""

import re
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MIGRATION_0018 = Path(__file__).resolve().with_name("0018_v2_facturation_abonnement.py")

_AJOUTS = (
    """
ALTER TABLE facture
  ADD COLUMN remise_globale_type   varchar(20),
  ADD COLUMN remise_globale_valeur numeric(10,2),
  ADD COLUMN remise_globale_ht     numeric(12,2) NOT NULL DEFAULT 0,
  ADD CONSTRAINT ck_facture_remise_globale CHECK (
    (remise_globale_type IS NULL AND remise_globale_valeur IS NULL)
    OR (remise_globale_type = 'POURCENTAGE' AND remise_globale_valeur BETWEEN 0 AND 100)
    OR (remise_globale_type = 'MONTANT' AND remise_globale_valeur >= 0)
  ),
  ADD CONSTRAINT ck_facture_remise_globale_ht CHECK (remise_globale_ht >= 0)
""",
    """
ALTER TABLE ligne_facture
  ADD COLUMN facture_deduite_id uuid,
  ADD COLUMN tva_deduite        numeric(12,2),
  ADD CONSTRAINT ck_ligne_facture_deduction
    CHECK ((facture_deduite_id IS NULL) = (tva_deduite IS NULL)),
  ADD CONSTRAINT fk_ligne_facture_deduite FOREIGN KEY (facture_deduite_id, entreprise_id)
    REFERENCES facture (id, entreprise_id)
""",
    "CREATE INDEX ix_ligne_facture_deduite ON ligne_facture (facture_deduite_id) WHERE facture_deduite_id IS NOT NULL",
    "CREATE INDEX ix_facture_origine ON facture (facture_origine_id) WHERE facture_origine_id IS NOT NULL",
)

_RETRAITS = (
    "DROP INDEX ix_facture_origine",
    "ALTER TABLE ligne_facture DROP COLUMN facture_deduite_id, DROP COLUMN tva_deduite",
    "ALTER TABLE facture DROP COLUMN remise_globale_type, DROP COLUMN remise_globale_valeur, DROP COLUMN remise_globale_ht",
)


def _immuable_0018() -> str:
    trouve = re.search(
        r"^CREATE OR REPLACE FUNCTION trg_facture_immuable\(.*?^END \$\$;",
        _MIGRATION_0018.read_text(encoding="utf-8"),
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"trg_facture_immuable introuvable dans {_MIGRATION_0018.name}")
    return trouve.group(0)


def _immuable_0021() -> str:
    fonction = _immuable_0018()
    for etat in ("NEW", "OLD"):
        cible = f"{etat}.pourcentage_acompte, "
        if fonction.count(cible) != 1:
            raise RuntimeError("Liste des colonnes figées introuvable (trg_facture_immuable)")
        fonction = fonction.replace(
            cible,
            f"{cible}{etat}.remise_globale_type, {etat}.remise_globale_valeur, "
            f"{etat}.remise_globale_ht, ",
        )
    return fonction


def upgrade() -> None:
    for sql in _AJOUTS:
        op.execute(sql)
    op.execute(_immuable_0021())


def downgrade() -> None:
    op.execute(_immuable_0018())
    for sql in _RETRAITS:
        op.execute(sql)
