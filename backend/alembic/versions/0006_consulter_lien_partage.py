# ruff: noqa: E501  (script SQL embarqué)
"""`consulter_lien_partage` utilisable : colonne `expire_le` qualifiée — m6_documents (DEC-036).

La fonction du MPD déclare `RETURNS TABLE (devis_id, pdf_url, numero_devis, expire_le)`. En
PL/pgSQL, ces colonnes de sortie sont aussi des variables : dans
`SELECT * INTO v_p FROM lien_partage_devis WHERE ... AND expire_le > now()`, PostgreSQL ne
sait pas si `expire_le` désigne la colonne ou la variable, et chaque appel échouait
(« column reference "expire_le" is ambiguous ») : aucun lien public ne pouvait s'ouvrir.

Correctif (une seule ligne change) : la colonne est qualifiée par sa table. Signature,
SECURITY DEFINER, search_path et contrôles (lien ni révoqué ni expiré, compteur de
consultations) inchangés ; `CREATE OR REPLACE` conserve propriétaire et droits (EXECUTE à
auth_user seulement).

Downgrade : restaure la fonction à l'identique depuis la copie figée du MPD
(`alembic/sql/0001_mpd_v2.sql`, DEC-003).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03
"""

import re
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MPD_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "0001_mpd_v2.sql"

FILTRE_MPD = "     AND expire_le > now()\n"
FILTRE_0006 = (
    "     AND lien_partage_devis.expire_le > now()  -- 0006 (DEC-036) : colonne qualifiée\n"
)


def fonction_du_mpd() -> str:
    """Définition d'origine de `consulter_lien_partage`, extraite de la copie figée du MPD."""
    sql = MPD_SQL_PATH.read_text(encoding="utf-8")
    trouve = re.search(
        r"^CREATE OR REPLACE FUNCTION consulter_lien_partage\(p_token_hash char\(64\)\).*?^END \$\$;",
        sql,
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"consulter_lien_partage introuvable dans {MPD_SQL_PATH.name}")
    return trouve.group(0)


def fonction_0006() -> str:
    origine = fonction_du_mpd()
    if origine.count(FILTRE_MPD) != 1:
        raise RuntimeError("Filtre d'expiration introuvable dans consulter_lien_partage du MPD")
    return origine.replace(FILTRE_MPD, FILTRE_0006)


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
    _execute_script(fonction_0006())


def downgrade() -> None:
    _execute_script(fonction_du_mpd())
