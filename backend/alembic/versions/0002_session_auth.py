# ruff: noqa: E501  (script SQL embarqué)
"""Sessions d'authentification (refresh tokens opaques, rotation, révocation) — m1_auth.

Écart assumé par rapport au MPD V2 (cf. DEC-004) : le MPD ne prévoit aucune table de
sessions alors que `/auth/refresh` et `/auth/logout` exigent une révocation réelle.

Modèle de droits (identique à `jeton_authentification`) :
  * `app_user`        : AUCUN droit (REVOKE ALL) ;
  * `auth_user`       : AUCUN droit direct, uniquement EXECUTE sur les 4 fonctions ;
  * `backoffice_user` : CRUD (support / nettoyage) ;
  * RLS ENABLE + FORCE, policies isolation_tenant / backoffice_access / owner_access
    (les fonctions SECURITY DEFINER s'exécutent sous le rôle propriétaire).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-25
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SQL = r"""
CREATE TABLE session_auth (
  id              uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id   uuid NOT NULL REFERENCES entreprise(id),
  utilisateur_id  uuid NOT NULL,
  token_hash      char(64) NOT NULL UNIQUE,         -- SHA-256 hexadécimal du refresh token opaque
  expire_le       timestamptz NOT NULL,
  revoque_le      timestamptz,                      -- logout, rotation, reset MDP, réutilisation détectée
  remplace_le     timestamptz,                      -- renseigné quand la session a été remplacée par rotation
  created_at      timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_session_utilisateur FOREIGN KEY (utilisateur_id, entreprise_id)
    REFERENCES utilisateur (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT ck_session_expire CHECK (expire_le > created_at)
);

CREATE INDEX ix_session_utilisateur_actives ON session_auth (utilisateur_id) WHERE revoque_le IS NULL;
CREATE INDEX ix_session_entreprise ON session_auth (entreprise_id);

-- Création d'une session (login). Défense en profondeur : compte vérifié et non clôturé.
CREATE OR REPLACE FUNCTION creer_session(
  p_utilisateur_id uuid,
  p_token_hash char(64),
  p_duree interval DEFAULT interval '30 days'
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_ent uuid; v_id uuid;
BEGIN
  SELECT u.entreprise_id INTO v_ent
    FROM utilisateur u
    JOIN entreprise e ON e.id = u.entreprise_id
   WHERE u.id = p_utilisateur_id
     AND u.supprime_le IS NULL
     AND u.email_verifie
     AND e.statut_abonnement <> 'CLOTURE';
  IF NOT FOUND THEN RAISE EXCEPTION 'Utilisateur introuvable ou compte inactif'; END IF;

  INSERT INTO session_auth (entreprise_id, utilisateur_id, token_hash, expire_le)
  VALUES (v_ent, p_utilisateur_id, p_token_hash, now() + p_duree)
  RETURNING id INTO v_id;
  RETURN v_id;
END $$;

-- Rotation d'un refresh token. Retourne ZÉRO ligne si la session est invalide (inconnue,
-- révoquée, expirée, compte inactif). Pas de RAISE : une exception annulerait la révocation
-- en cascade effectuée lors de la détection d'un refresh token rejoué.
CREATE OR REPLACE FUNCTION rotater_session(
  p_ancien_hash char(64),
  p_nouveau_hash char(64),
  p_duree interval DEFAULT interval '30 days'
) RETURNS TABLE (utilisateur_id uuid, entreprise_id uuid, role varchar)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
#variable_conflict use_column
DECLARE v_s session_auth%ROWTYPE;
BEGIN
  SELECT * INTO v_s FROM session_auth WHERE token_hash = p_ancien_hash FOR UPDATE;
  IF NOT FOUND THEN RETURN; END IF;

  IF v_s.revoque_le IS NOT NULL THEN
    -- Refresh token déjà roté puis rejoué : vol probable, on coupe toutes les sessions.
    IF v_s.remplace_le IS NOT NULL THEN
      UPDATE session_auth SET revoque_le = now()
       WHERE session_auth.utilisateur_id = v_s.utilisateur_id AND revoque_le IS NULL;
    END IF;
    RETURN;
  END IF;

  IF v_s.expire_le <= now() THEN RETURN; END IF;

  PERFORM 1
     FROM utilisateur u
     JOIN entreprise e ON e.id = u.entreprise_id
    WHERE u.id = v_s.utilisateur_id
      AND u.supprime_le IS NULL
      AND u.email_verifie
      AND e.statut_abonnement <> 'CLOTURE';
  IF NOT FOUND THEN RETURN; END IF;

  UPDATE session_auth SET revoque_le = now(), remplace_le = now() WHERE id = v_s.id;
  INSERT INTO session_auth (entreprise_id, utilisateur_id, token_hash, expire_le)
  VALUES (v_s.entreprise_id, v_s.utilisateur_id, p_nouveau_hash, now() + p_duree);

  RETURN QUERY
    SELECT u.id, u.entreprise_id, u.role FROM utilisateur u WHERE u.id = v_s.utilisateur_id;
END $$;

-- Logout : révocation idempotente d'une session (aucune erreur si inconnue).
CREATE OR REPLACE FUNCTION revoquer_session(p_token_hash char(64)) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  UPDATE session_auth SET revoque_le = now()
   WHERE token_hash = p_token_hash AND revoque_le IS NULL
$$;

-- Reset MDP : révocation de toutes les sessions actives d'un utilisateur.
CREATE OR REPLACE FUNCTION revoquer_sessions_utilisateur(p_utilisateur_id uuid) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_n integer;
BEGIN
  UPDATE session_auth SET revoque_le = now()
   WHERE utilisateur_id = p_utilisateur_id AND revoque_le IS NULL;
  GET DIAGNOSTICS v_n = ROW_COUNT;
  RETURN v_n;
END $$;

-- RLS (RG_06) : mêmes politiques que les autres tables tenant.
ALTER TABLE session_auth ENABLE ROW LEVEL SECURITY;
ALTER TABLE session_auth FORCE ROW LEVEL SECURITY;

CREATE POLICY isolation_tenant ON session_auth FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id());
CREATE POLICY backoffice_access ON session_auth FOR ALL TO backoffice_user
  USING (true) WITH CHECK (true);

DO $$
BEGIN
  EXECUTE format('CREATE POLICY owner_access ON session_auth FOR ALL TO %I USING (true) WITH CHECK (true)', current_user);
END $$;

-- Droits : aucun accès direct pour app_user et auth_user.
REVOKE ALL ON session_auth FROM PUBLIC, app_user, auth_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON session_auth TO backoffice_user;

REVOKE ALL ON FUNCTION creer_session(uuid, char, interval) FROM PUBLIC;
REVOKE ALL ON FUNCTION rotater_session(char, char, interval) FROM PUBLIC;
REVOKE ALL ON FUNCTION revoquer_session(char) FROM PUBLIC;
REVOKE ALL ON FUNCTION revoquer_sessions_utilisateur(uuid) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION creer_session(uuid, char, interval) TO auth_user;
GRANT EXECUTE ON FUNCTION rotater_session(char, char, interval) TO auth_user;
GRANT EXECUTE ON FUNCTION revoquer_session(char) TO auth_user;
GRANT EXECUTE ON FUNCTION revoquer_sessions_utilisateur(uuid) TO auth_user;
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
    op.execute("DROP FUNCTION IF EXISTS revoquer_sessions_utilisateur(uuid)")
    op.execute("DROP FUNCTION IF EXISTS revoquer_session(char)")
    op.execute("DROP FUNCTION IF EXISTS rotater_session(char, char, interval)")
    op.execute("DROP FUNCTION IF EXISTS creer_session(uuid, char, interval)")
    op.execute("DROP TABLE IF EXISTS session_auth CASCADE")
