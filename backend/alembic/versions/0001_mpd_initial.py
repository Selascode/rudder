"""MPD initial V2 : tables, contraintes, index, triggers, fonctions, RLS et droits.

Applique la copie figée ``alembic/sql/0001_mpd_v2.sql`` de
``docs/02_MPD_Base_De_Donnees.sql`` (cf. DEC-003).

Compatibilité avec ``docker/postgres/init-roles.sql`` : les rôles y sont créés
avec LOGIN ; le MPD ne les recrée que s'ils n'existent pas (``IF NOT EXISTS``) et
ne modifie pas leurs attributs. Les extensions utilisent ``CREATE EXTENSION IF NOT
EXISTS``. Le downgrade ne supprime donc ni les rôles ni les extensions.

Revision ID: 0001
Revises:
Create Date: 2026-11-25
"""

import re
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MPD_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "0001_mpd_v2.sql"

APP_ROLES = ("app_user", "auth_user", "backoffice_user")


def _load_mpd_sql() -> str:
    sql = MPD_SQL_PATH.read_text(encoding="utf-8")
    # La transaction est portée par Alembic : un BEGIN/COMMIT résiduel casserait
    # l'atomicité de la migration et de la mise à jour d'alembic_version.
    if re.search(r"^\s*(BEGIN|COMMIT|ROLLBACK)\s*;", sql, flags=re.IGNORECASE | re.MULTILINE):
        raise RuntimeError(f"{MPD_SQL_PATH.name} ne doit contenir aucun BEGIN/COMMIT/ROLLBACK")
    return sql


def _execute_script(sql: str) -> None:
    """Exécute un script SQL multi-instructions (blocs $$, DO, plpgsql).

    SQLAlchemy + asyncpg passe par des requêtes préparées, qui refusent plusieurs
    instructions : on utilise la connexion asyncpg brute (protocole simple), sur la
    MÊME connexion et dans la MÊME transaction que celle ouverte par Alembic.
    """
    ctx = op.get_context()
    if ctx.as_sql:  # alembic upgrade --sql : émission brute du script
        ctx.impl.static_output(sql)
        return

    bind = op.get_bind()
    raw = bind.connection.driver_connection
    if raw is None:
        raise RuntimeError("Connexion asyncpg sous-jacente indisponible")
    if not raw.is_in_transaction():
        bind.exec_driver_sql("SELECT 1")  # démarre la transaction paresseuse de l'adaptateur
    if not raw.is_in_transaction():
        raise RuntimeError("La migration doit s'exécuter dans la transaction Alembic")
    await_only(raw.execute(sql))


def upgrade() -> None:
    _execute_script(_load_mpd_sql())

    # Le GRANT ... ON ALL TABLES du MPD couvre aussi alembic_version, créée avant
    # cette migration : aucun rôle applicatif ne doit pouvoir y lire ou écrire.
    op.execute(f"REVOKE ALL ON TABLE alembic_version FROM PUBLIC, {', '.join(APP_ROLES)}")


# Tables du MPD (DROP ... CASCADE emporte index, contraintes, triggers et politiques RLS).
_TABLES = (
    "journal_administration",
    "journal_audit",
    "piece_jointe_note",
    "envoi_devis",
    "lien_partage_devis",
    "ligne_devis",
    "devis_total_tva",
    "devis",
    "compteur_numerotation",
    "dossier_devis",
    "signalement_ia",
    "saisie_ecrite",
    "enregistrement_vocal",
    "demande_source",
    "alias_prestation",
    "prestation_catalogue",
    "chantier",
    "client",
    "consentement_utilisateur",
    "jeton_authentification",
    "utilisateur",
    "entreprise",
)

# Fonctions dépendant des types-lignes des tables : supprimées avant les tables.
_FONCTIONS_METIER = (
    "valider_devis(uuid)",
    "creer_nouvelle_version(uuid)",
    "creer_compte(text, text, text, text)",
    "utilisateur_par_email(text)",
    "creer_jeton_auth(uuid, varchar, char, interval)",
    "consommer_jeton_auth(char, varchar, text)",
    "consulter_lien_partage(char)",
    "cloturer_et_anonymiser_compte(uuid, uuid)",
)

# Fonctions triggers et utilitaires (uuid_v7 est référencée par les DEFAULT des tables).
_FONCTIONS_SOCLE = (
    "trg_consentement_garde()",
    "trg_demande_source_garde()",
    "trg_vocal_consentement()",
    "trg_dossier_numero_immuable()",
    "trg_devis_insert_garde()",
    "trg_devis_garde()",
    "trg_devis_nettoyer_dossier()",
    "trg_bloquer_si_devis_fige()",
    "trg_partage_ou_envoi_garde()",
    "trg_devis_audit()",
    "trg_journal_immuable()",
    "app_entreprise_id()",
    "app_utilisateur_id()",
    "uuid_v7()",
)


def downgrade() -> None:
    for fn in _FONCTIONS_METIER:
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
    op.execute(f"DROP TABLE IF EXISTS {', '.join(_TABLES)} CASCADE")
    for fn in _FONCTIONS_SOCLE:
        op.execute(f"DROP FUNCTION IF EXISTS {fn}")
    # Rétablit le droit par défaut de PostgreSQL 15+ révoqué par le MPD.
    op.execute("GRANT USAGE ON SCHEMA public TO PUBLIC")
    # Rôles (init-roles.sql, niveau cluster) et extensions conservés volontairement.
