"""Limite d'essais de connexion, artisans et équipe du back-office (DEC-075).

Sur 15 minutes glissantes, échecs admis : 5 par compte depuis une même adresse, 20 par compte
toutes adresses confondues, 50 par adresse. L'essai est réservé AVANT la vérification du mot de
passe (une rafale simultanée ne passe pas) et effacé si la connexion réussit.

La table ne contient que des empreintes HMAC (email, adresse IP), purgées dès qu'elles sortent
de la fenêtre. Aucun rôle applicatif n'y accède : uniquement par les fonctions SECURITY DEFINER.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-13
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SQL = r"""
-- Pas d'entreprise_id : l'essai précède l'authentification (compte peut-être inexistant).
CREATE TABLE tentative_connexion (
  id              uuid PRIMARY KEY DEFAULT uuid_v7(),
  compte_hash     char(64) NOT NULL,
  ip_hash         char(64),                 -- NULL : adresse du client inconnue
  utilisateur_id  uuid,                     -- déblocage après réinitialisation du mot de passe
  created_at      timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX ix_tentative_connexion_compte ON tentative_connexion (compte_hash, created_at);
CREATE INDEX ix_tentative_connexion_ip ON tentative_connexion (ip_hash, created_at);
CREATE INDEX ix_tentative_connexion_date ON tentative_connexion (created_at);
CREATE INDEX ix_tentative_connexion_utilisateur ON tentative_connexion (utilisateur_id)
  WHERE utilisateur_id IS NOT NULL;

-- Réserve un essai. Renvoie 0 si la connexion peut être tentée, sinon le nombre de secondes à
-- attendre ; un essai refusé n'est PAS enregistré (le blocage ne se prolonge pas tout seul et
-- une seule adresse ne peut pas atteindre le seuil global d'un compte).
CREATE FUNCTION reserver_tentative_connexion(
  p_compte_hash char(64),
  p_ip_hash char(64),
  p_utilisateur_id uuid DEFAULT NULL
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  c_fenetre              CONSTANT interval := interval '15 minutes';
  c_max_compte_adresse   CONSTANT integer := 5;
  c_max_compte           CONSTANT integer := 20;
  c_max_adresse          CONSTANT integer := 50;
  v_maintenant           timestamptz;
  v_plus_ancien          timestamptz;
BEGIN
  -- Compter puis insérer sans concurrence ; toujours l'adresse puis le compte (pas d'interblocage).
  IF p_ip_hash IS NOT NULL THEN
    PERFORM pg_advisory_xact_lock(hashtextextended('connexion:adresse:' || p_ip_hash, 0));
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('connexion:compte:' || p_compte_hash, 0));
  v_maintenant := clock_timestamp();

  -- Pour chaque seuil atteint : l'essai dont la sortie de fenêtre rouvre une place.
  SELECT greatest(
    (SELECT t.created_at FROM tentative_connexion t
      WHERE t.compte_hash = p_compte_hash AND t.ip_hash IS NOT DISTINCT FROM p_ip_hash
        AND t.created_at > v_maintenant - c_fenetre
      ORDER BY t.created_at DESC OFFSET c_max_compte_adresse - 1 LIMIT 1),
    (SELECT t.created_at FROM tentative_connexion t
      WHERE t.compte_hash = p_compte_hash
        AND t.created_at > v_maintenant - c_fenetre
      ORDER BY t.created_at DESC OFFSET c_max_compte - 1 LIMIT 1),
    (SELECT t.created_at FROM tentative_connexion t
      WHERE t.ip_hash = p_ip_hash
        AND t.created_at > v_maintenant - c_fenetre
      ORDER BY t.created_at DESC OFFSET c_max_adresse - 1 LIMIT 1)
  ) INTO v_plus_ancien;
  IF v_plus_ancien IS NOT NULL THEN
    RETURN greatest(1, ceil(extract(epoch FROM v_plus_ancien + c_fenetre - v_maintenant)))::integer;
  END IF;

  INSERT INTO tentative_connexion (compte_hash, ip_hash, utilisateur_id, created_at)
  VALUES (p_compte_hash, p_ip_hash, p_utilisateur_id, v_maintenant);

  -- Minimisation : les essais sortis de la fenêtre ne servent plus à rien.
  DELETE FROM tentative_connexion WHERE id IN (
    SELECT t.id FROM tentative_connexion t
     WHERE t.created_at <= v_maintenant - c_fenetre
     ORDER BY t.created_at LIMIT 500
       FOR UPDATE SKIP LOCKED
  );
  RETURN 0;
END $$;

-- Connexion réussie : les essais de CE compte depuis CETTE adresse ne comptent plus.
CREATE FUNCTION effacer_tentatives_connexion(p_compte_hash char(64), p_ip_hash char(64))
RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  DELETE FROM tentative_connexion
   WHERE compte_hash = p_compte_hash AND ip_hash IS NOT DISTINCT FROM p_ip_hash
$$;

-- Mot de passe réinitialisé par le lien reçu par email : le titulaire est débloqué partout.
CREATE FUNCTION effacer_tentatives_utilisateur(p_utilisateur_id uuid) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
  DELETE FROM tentative_connexion WHERE utilisateur_id = p_utilisateur_id
$$;

ALTER TABLE tentative_connexion ENABLE ROW LEVEL SECURITY;
ALTER TABLE tentative_connexion FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
  EXECUTE format('CREATE POLICY owner_access ON tentative_connexion FOR ALL TO %I USING (true) WITH CHECK (true)',
                 current_user);
END $$;

REVOKE ALL ON tentative_connexion FROM PUBLIC, app_user, auth_user, backoffice_user;
REVOKE ALL ON FUNCTION reserver_tentative_connexion(char, char, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION effacer_tentatives_connexion(char, char) FROM PUBLIC;
REVOKE ALL ON FUNCTION effacer_tentatives_utilisateur(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reserver_tentative_connexion(char, char, uuid) TO auth_user, backoffice_user;
GRANT EXECUTE ON FUNCTION effacer_tentatives_connexion(char, char) TO auth_user, backoffice_user;
GRANT EXECUTE ON FUNCTION effacer_tentatives_utilisateur(uuid) TO auth_user;
"""  # noqa: E501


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
    op.execute("DROP FUNCTION IF EXISTS effacer_tentatives_utilisateur(uuid)")
    op.execute("DROP FUNCTION IF EXISTS effacer_tentatives_connexion(char, char)")
    op.execute("DROP FUNCTION IF EXISTS reserver_tentative_connexion(char, char, uuid)")
    op.execute("DROP TABLE IF EXISTS tentative_connexion")
