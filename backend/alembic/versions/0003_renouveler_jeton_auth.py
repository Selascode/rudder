# ruff: noqa: E501  (script SQL embarqué)
"""Renvoi d'un jeton à usage unique avec invalidation des précédents — m1_auth (cf. DEC-013).

`creer_jeton_auth` (MPD, migration 0001) ajoute un jeton sans toucher aux précédents.
Pour le renvoi de l'email de vérification (écrans E24 / D14), l'ancien lien doit être
désactivé dès l'émission du suivant. `renouveler_jeton_auth`, dans une seule transaction :
  1. verrouille l'utilisateur et vérifie qu'il est éligible (non supprimé, entreprise non
     clôturée et, pour une vérification d'email, email pas encore vérifié) ;
  2. refuse silencieusement un renvoi rapproché (délai minimal entre deux jetons) ;
  3. invalide les jetons actifs du même type (`consomme_le = now()`) ;
  4. crée le nouveau jeton.
Retourne l'id du nouveau jeton, ou NULL (aucune erreur levée : la route reste neutre).

Droits : EXECUTE réservé à `auth_user` ; aucune modification de table ni de politique RLS.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SQL = r"""
CREATE OR REPLACE FUNCTION renouveler_jeton_auth(
  p_utilisateur_id uuid,
  p_type_jeton varchar,
  p_token_hash char(64),
  p_duree interval,
  p_delai_min interval DEFAULT interval '60 seconds'
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_ent uuid; v_id uuid;
BEGIN
  -- Verrou sur l'utilisateur : deux renvois concurrents sont sérialisés.
  SELECT u.entreprise_id INTO v_ent
    FROM utilisateur u
    JOIN entreprise e ON e.id = u.entreprise_id
   WHERE u.id = p_utilisateur_id
     AND u.supprime_le IS NULL
     AND e.statut_abonnement <> 'CLOTURE'
     AND (p_type_jeton <> 'VERIFICATION_EMAIL' OR NOT u.email_verifie)
     FOR UPDATE OF u;
  IF NOT FOUND THEN RETURN NULL; END IF;

  -- Anti-abus : pas de nouveau jeton si le précédent du même type est trop récent.
  PERFORM 1 FROM jeton_authentification
   WHERE utilisateur_id = p_utilisateur_id
     AND type_jeton = p_type_jeton
     AND created_at > now() - p_delai_min;
  IF FOUND THEN RETURN NULL; END IF;

  -- Invalidation des jetons encore utilisables : consomme_le marque aussi un jeton
  -- invalidé par renvoi (consommer_jeton_auth le refusera ensuite).
  UPDATE jeton_authentification SET consomme_le = now()
   WHERE utilisateur_id = p_utilisateur_id
     AND type_jeton = p_type_jeton
     AND consomme_le IS NULL
     AND expire_le > now();

  INSERT INTO jeton_authentification (entreprise_id, utilisateur_id, type_jeton, token_hash, expire_le)
  VALUES (v_ent, p_utilisateur_id, p_type_jeton, p_token_hash, now() + p_duree)
  RETURNING id INTO v_id;
  RETURN v_id;
END $$;

REVOKE ALL ON FUNCTION renouveler_jeton_auth(uuid, varchar, char, interval, interval) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION renouveler_jeton_auth(uuid, varchar, char, interval, interval) TO auth_user;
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
    _execute_script(_SQL)


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS renouveler_jeton_auth(uuid, varchar, char, interval, interval)"
    )
