# ruff: noqa: E501  (script SQL embarqué)
"""`creer_nouvelle_version` utilisable par app_user, RLS conservé — m5_devis (cf. DEC-032).

La fonction du MPD (SECURITY INVOKER) verrouille le dossier par
`PERFORM 1 FROM dossier_devis ... FOR UPDATE`. Un verrou de ligne exige le droit UPDATE,
que le MPD retire à app_user sur `dossier_devis` (numéro géré par `valider_devis`) : l'appel
échouait en « permission denied » et RG_05 était inutilisable depuis l'API.

Correctif (une seule ligne change) : le verrou porte sur les versions du dossier
(`devis`, où app_user a UPDATE). La fonction reste SECURITY INVOKER : le RLS s'y applique
pleinement, aucun droit n'est ajouté. Deux nouvelles versions simultanées du même dossier
restent impossibles : `uq_devis_version_en_cours` et `uq_devis_version` en filet.
`CREATE OR REPLACE` conserve propriétaire et droits (EXECUTE à app_user).

Downgrade : restaure la fonction à l'identique depuis la copie figée du MPD
(`alembic/sql/0001_mpd_v2.sql`, DEC-003).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03
"""

import re
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MPD_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "0001_mpd_v2.sql"

VERROU_MPD = "  PERFORM 1 FROM dossier_devis WHERE id = src.dossier_id FOR UPDATE;\n"
VERROU_0005 = (
    "  -- 0005 (DEC-032) : verrou sur les versions du dossier, permis à app_user sous RLS\n"
    "  PERFORM 1 FROM devis WHERE dossier_id = src.dossier_id FOR UPDATE;\n"
)


def fonction_du_mpd() -> str:
    """Définition d'origine de `creer_nouvelle_version`, extraite de la copie figée du MPD."""
    sql = MPD_SQL_PATH.read_text(encoding="utf-8")
    trouve = re.search(
        r"^CREATE OR REPLACE FUNCTION creer_nouvelle_version\(p_devis_id uuid\).*?^END \$\$;",
        sql,
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"creer_nouvelle_version introuvable dans {MPD_SQL_PATH.name}")
    return trouve.group(0)


def fonction_0005() -> str:
    origine = fonction_du_mpd()
    if origine.count(VERROU_MPD) != 1:
        raise RuntimeError("Verrou du dossier introuvable dans creer_nouvelle_version du MPD")
    return origine.replace(VERROU_MPD, VERROU_0005)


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
    _execute_script(fonction_0005())


def downgrade() -> None:
    _execute_script(fonction_du_mpd())
