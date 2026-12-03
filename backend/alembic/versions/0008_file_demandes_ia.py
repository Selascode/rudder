# ruff: noqa: E501  (script SQL embarqué)
"""File du worker IA : `reclamer_demande()` — m2_ia (DEC-039).

Le worker tourne sous app_user (docs/03) : la RLS ne lui montre que les demandes de
l'entreprise du contexte, or il doit dépiler celles de toutes les entreprises. Cette
fonction, SECURITY DEFINER (propriétaire : politique owner_access), est la seule passerelle :

* elle verrouille la plus ancienne demande à traiter (`FOR UPDATE SKIP LOCKED` : deux workers
  ne prennent jamais la même) via `ix_demande_queue` ;
* elle la fait avancer d'un cran (ENVOYE -> TRANSCRIPTION pour un vocal, EXTRACTION pour un
  écrit), ce qui renouvelle `updated_at` (bail) ;
* une demande restée en TRANSCRIPTION ou EXTRACTION au-delà du bail (worker arrêté en route)
  est reprise à son étape, sa tentative comptée ; après `p_max_tentatives`, elle passe en
  ERREUR (l'artisan peut « Réessayer », US-09) au lieu de boucler ;
* elle ne rend que des identifiants : le traitement se fait ensuite sous app_user, dans le
  contexte de l'entreprise rendue (RLS pleine).

`p_entreprise_id` restreint la file à une entreprise (tests sur la base partagée).
EXECUTE retiré à PUBLIC, accordé à app_user seul.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FONCTION = """
CREATE FUNCTION reclamer_demande(
  p_bail            interval,
  p_max_tentatives  integer,
  p_entreprise_id   uuid DEFAULT NULL
) RETURNS TABLE (demande_id uuid, entreprise_id uuid, utilisateur_id uuid,
                 type_source varchar, statut varchar)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
#variable_conflict use_column
BEGIN
  RETURN QUERY
  WITH cible AS (
    SELECT d.id
      FROM demande_source d
     WHERE (d.statut = 'ENVOYE'
            OR (d.statut IN ('TRANSCRIPTION', 'EXTRACTION') AND d.updated_at < now() - p_bail))
       AND (p_entreprise_id IS NULL OR d.entreprise_id = p_entreprise_id)
     ORDER BY d.created_at
     LIMIT 1
     FOR UPDATE SKIP LOCKED
  )
  UPDATE demande_source d
     SET statut = CASE
                    WHEN d.statut = 'ENVOYE' AND d.type_source = 'VOCAL' THEN 'TRANSCRIPTION'
                    WHEN d.statut = 'ENVOYE' THEN 'EXTRACTION'
                    WHEN d.nb_tentatives + 1 >= p_max_tentatives THEN 'ERREUR'
                    ELSE d.statut
                  END,
         nb_tentatives = CASE WHEN d.statut = 'ENVOYE' THEN d.nb_tentatives
                              ELSE d.nb_tentatives + 1 END,
         erreur_message = CASE
                            WHEN d.statut <> 'ENVOYE' AND d.nb_tentatives + 1 >= p_max_tentatives
                            THEN 'Le traitement a été interrompu plusieurs fois.'
                          END
    FROM cible
   WHERE d.id = cible.id
  RETURNING d.id, d.entreprise_id, d.utilisateur_id, d.type_source, d.statut;
END $$;

COMMENT ON FUNCTION reclamer_demande(interval, integer, uuid) IS
  'File du worker IA : réclame une demande toutes entreprises confondues (migration 0008, DEC-039).';

REVOKE ALL ON FUNCTION reclamer_demande(interval, integer, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reclamer_demande(interval, integer, uuid) TO app_user;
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
    _execute_script(FONCTION)


def downgrade() -> None:
    _execute_script("DROP FUNCTION reclamer_demande(interval, integer, uuid);\n")
