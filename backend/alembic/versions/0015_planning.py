# ruff: noqa: E501  (script SQL embarqué)
"""Planning des interventions (E07, E22) — module m9_planning.

Table `intervention` sous FORCE RLS (RG_06), rattachable à un client, un chantier et/ou
un devis. Aucun accès pour `auth_user` ni `backoffice_user` (moindre privilège : contenu
métier illisible par le back-office).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-08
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
        CREATE TABLE intervention (
          id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          entreprise_id uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
          client_id     uuid REFERENCES client(id) ON DELETE SET NULL,
          chantier_id   uuid REFERENCES chantier(id) ON DELETE SET NULL,
          devis_id      uuid REFERENCES devis(id) ON DELETE SET NULL,
          titre         varchar(200) NOT NULL,
          date_debut    timestamptz NOT NULL,
          date_fin      timestamptz NOT NULL,
          statut        varchar(20) NOT NULL DEFAULT 'PLANIFIEE',
          notes         text,
          created_at    timestamptz NOT NULL DEFAULT now(),
          updated_at    timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT ck_intervention_dates CHECK (date_fin > date_debut),
          CONSTRAINT ck_intervention_statut CHECK (
            statut IN ('PLANIFIEE', 'EN_COURS', 'TERMINEE', 'ANNULEE')
          ),
          CONSTRAINT ck_intervention_titre CHECK (length(trim(titre)) > 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_intervention_entreprise_date
          ON intervention (entreprise_id, date_debut, date_fin)
        """
    )
    op.execute("ALTER TABLE intervention ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE intervention FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY isolation_tenant ON intervention FOR ALL TO app_user
          USING (entreprise_id = app_entreprise_id())
          WITH CHECK (entreprise_id = app_entreprise_id())
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          EXECUTE format(
            'CREATE POLICY owner_access ON intervention FOR ALL TO %I USING (true) WITH CHECK (true)',
            current_user
          );
        END $$
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON intervention TO app_user")


def downgrade() -> None:
    op.execute("REVOKE ALL ON intervention FROM app_user")
    op.execute("DROP TABLE IF EXISTS intervention")
