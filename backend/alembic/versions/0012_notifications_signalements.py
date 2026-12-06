# ruff: noqa: E501  (script SQL embarqué)
"""Notifications de traitement (US-11) et signalements d'erreur IA (US-12) — m1, m2, m7.

1. `utilisateur.notifications_email_actives` : interrupteur par utilisateur (vrai par défaut)
   pour recevoir un e-mail neutre du worker quand une dictée passe à PRET ou ERREUR (US-11).
   Droit UPDATE accordé à `app_user` sur cette seule colonne.
2. `demande_source.notification_vue_le` : horodatage d'accusé de lecture du bandeau in-app
   (US-11), remis à NULL si l'artisan relance la dictée (« Réessayer »).
3. `signalement_ia.objet` + contrainte sur `commentaire` (≤ 1 000 car., jamais vide) : l'artisan
   catégorise son signalement (US-12). `objet` et `commentaire` deviennent lisibles par
   `backoffice_user` (arbitrage du 2026-12-04) ; transcriptions, saisies et audios restent
   verrouillés (0010).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MONTEE = """
ALTER TABLE utilisateur
  ADD COLUMN notifications_email_actives boolean NOT NULL DEFAULT true;

GRANT UPDATE (notifications_email_actives) ON utilisateur TO app_user;

ALTER TABLE demande_source
  ADD COLUMN notification_vue_le timestamptz;

ALTER TABLE signalement_ia
  ADD COLUMN objet varchar(40) NOT NULL DEFAULT 'AUTRE',
  ADD CONSTRAINT ck_signalement_objet CHECK (
    objet IN ('TRANSCRIPTION', 'LIGNES', 'QUANTITE', 'CATALOGUE', 'CLIENT_ADRESSE', 'AUTRE')
  ),
  ADD CONSTRAINT ck_signalement_commentaire CHECK (
    commentaire IS NULL OR (btrim(commentaire) <> '' AND char_length(commentaire) <= 1000)
  );

GRANT SELECT (objet, commentaire) ON signalement_ia TO backoffice_user;
"""

DESCENTE = """
REVOKE ALL ON signalement_ia FROM backoffice_user;
GRANT SELECT (id, entreprise_id, demande_source_id, created_at) ON signalement_ia TO backoffice_user;

ALTER TABLE signalement_ia
  DROP CONSTRAINT ck_signalement_commentaire,
  DROP CONSTRAINT ck_signalement_objet,
  DROP COLUMN objet;

ALTER TABLE demande_source
  DROP COLUMN notification_vue_le;

ALTER TABLE utilisateur
  DROP COLUMN notifications_email_actives;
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
