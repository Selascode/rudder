# ruff: noqa: E501  (script SQL embarqué)
"""Collecte des retours bêta des testeurs dans l'application (FORCE RLS, DEC-069).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-11
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UPGRADE_SQL = r"""
CREATE TABLE feedback_beta (
  id              uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id   uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  utilisateur_id  uuid NOT NULL REFERENCES utilisateur(id) ON DELETE CASCADE,
  categorie       varchar(20) NOT NULL CHECK (categorie IN ('BUG', 'UX', 'IDEE', 'AUTRE')),
  note            smallint CHECK (note IS NULL OR (note >= 1 AND note <= 5)),
  page            varchar(255) NOT NULL CHECK (char_length(btrim(page)) >= 1),
  plateforme      varchar(20) NOT NULL DEFAULT 'web' CHECK (plateforme IN ('web', 'ios', 'android')),
  viewport        varchar(40),
  message         text NOT NULL CHECK (char_length(btrim(message)) BETWEEN 3 AND 2000),
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX idx_feedback_beta_entreprise_created
  ON feedback_beta (entreprise_id, created_at DESC);

ALTER TABLE feedback_beta ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback_beta FORCE ROW LEVEL SECURITY;

CREATE POLICY isolation_tenant ON feedback_beta
  FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id())
  WITH CHECK (entreprise_id = app_entreprise_id());

CREATE POLICY backoffice_access ON feedback_beta
  FOR SELECT TO backoffice_user
  USING (true);

REVOKE ALL ON feedback_beta FROM PUBLIC;
GRANT SELECT, INSERT ON feedback_beta TO app_user;
GRANT SELECT (id, entreprise_id, utilisateur_id, categorie, note, page, plateforme, viewport, message, created_at)
  ON feedback_beta TO backoffice_user;
"""

_DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS feedback_beta;
"""


def _execute_script(sql: str) -> None:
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
    _execute_script(_UPGRADE_SQL)


def downgrade() -> None:
    _execute_script(_DOWNGRADE_SQL)
