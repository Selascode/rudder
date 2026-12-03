# ruff: noqa: E501  (script SQL embarqué)
"""Saisies écrites effaçables comme les transcriptions — m2_ia / m8_jobs (DEC-041).

Le MPD ne prévoit la purge (US-45) que pour l'audio et sa transcription ; le texte tapé
(E09) contient les mêmes données (client, adresse, travaux). Décision du porteur de projet :
il suit la même règle. D'où, sur `saisie_ecrite` :

* `texte_saisi` devient facultatif (NULL après purge) ; le refus d'un texte vide reste ;
* `date_suppression_prevue` (7 jours par défaut, comme `enregistrement_vocal`) et
  `texte_supprime_le`, avec la même cohérence que pour les vocaux (purgé => texte NULL) ;
* index partiel `ix_ecrite_a_purger`, pendant de `ix_vocal_a_purger`.

Les saisies existantes reçoivent leur échéance depuis la date de la demande.
Descente : refusée s'il existe des textes déjà effacés (impossible de les restituer).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MONTEE = """
ALTER TABLE saisie_ecrite
  ADD COLUMN date_suppression_prevue timestamptz NOT NULL DEFAULT (now() + interval '7 days'),
  ADD COLUMN texte_supprime_le timestamptz;

UPDATE saisie_ecrite e
   SET date_suppression_prevue = d.created_at + interval '7 days'
  FROM demande_source d
 WHERE d.id = e.id;

ALTER TABLE saisie_ecrite
  ALTER COLUMN texte_saisi DROP NOT NULL,
  DROP CONSTRAINT ck_ecrite_texte,
  ADD CONSTRAINT ck_ecrite_texte CHECK (texte_saisi IS NULL OR btrim(texte_saisi) <> ''),
  ADD CONSTRAINT ck_ecrite_texte_present CHECK (texte_saisi IS NOT NULL OR texte_supprime_le IS NOT NULL),
  ADD CONSTRAINT ck_ecrite_purge CHECK (texte_supprime_le IS NULL OR texte_saisi IS NULL);

CREATE INDEX ix_ecrite_a_purger ON saisie_ecrite (date_suppression_prevue)
  WHERE texte_supprime_le IS NULL;
"""

DESCENTE = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM saisie_ecrite WHERE texte_supprime_le IS NOT NULL) THEN
    RAISE EXCEPTION 'Descente impossible : des saisies écrites ont déjà été effacées (US-45).';
  END IF;
END $$;

DROP INDEX ix_ecrite_a_purger;
ALTER TABLE saisie_ecrite
  DROP CONSTRAINT ck_ecrite_purge,
  DROP CONSTRAINT ck_ecrite_texte_present,
  DROP CONSTRAINT ck_ecrite_texte,
  ADD CONSTRAINT ck_ecrite_texte CHECK (btrim(texte_saisi) <> ''),
  ALTER COLUMN texte_saisi SET NOT NULL,
  DROP COLUMN texte_supprime_le,
  DROP COLUMN date_suppression_prevue;
"""


def _execute_script(sql: str) -> None:
    """Script multi-instructions via la connexion asyncpg brute (cf. 0001, DEC-003)."""
    ctx = op.get_context()
    if ctx.as_sql:
        ctx.impl.static_output(sql)
        return

    bind = op.get_bind()
    raw = bind.connection.driver_connection
    if raw is None:
        raise RuntimeError("Connexion asyncpg sous-jacente indisponible")
    if not raw.is_in_transaction():
        bind.exec_driver_sql("SELECT 1")
    if not raw.is_in_transaction():
        raise RuntimeError("La migration doit s'exécuter dans la transaction Alembic")
    await_only(raw.execute(sql))


def upgrade() -> None:
    _execute_script(MONTEE)


def downgrade() -> None:
    _execute_script(DESCENTE)
