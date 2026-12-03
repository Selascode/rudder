# ruff: noqa: E501  (script SQL embarqué)
"""Recherche insensible aux accents (prestations, clients, devis) — prérequis de M2 (DEC-038).

`normaliser_recherche(text)` : minuscules, lettres latines sans accents (« É » → « e »),
« œ » → « oe », « æ » → « ae », « ß » → « ss », apostrophes typographiques → « ' ». SQL pur,
IMMUTABLE (indexable), sans extension : rien à autoriser sur la base managée. Majuscules
accentuées traduites explicitement : le résultat ne dépend pas de la locale de la base.

Les index trigrammes du MPD sur `lower(...)` sont remplacés par des index sur l'expression
normalisée (mêmes colonnes, mêmes filtres). Downgrade : index du MPD recréés à l'identique.
Fonction pure laissée exécutable par tous les rôles (droit PUBLIC par défaut) : tout rôle
qui écrit dans ces tables doit pouvoir calculer l'expression indexée.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACCENTUES = "ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝàáâãäåçèéêëìíîïðñòóôõöøùúûüýÿĀāĂăĄąĆćĈĉĊċČčĎďĐđĒēĔĕĖėĘęĚěĜĝĞğĠġĢģĤĥĦħĨĩĪīĬĭĮįİıĴĵĶķĹĺĻļĽľŁłŃńŅņŇňŌōŎŏŐőŔŕŖŗŘřŚśŜŝŞşŠšŢţŤťŦŧŨũŪūŬŭŮůŰűŲųŴŵŶŷŸŹźŻżŽž’‘ʼ"
SANS_ACCENT = "aaaaaaceeeeiiiidnoooooouuuuyaaaaaaceeeeiiiidnoooooouuuuyyaaaaaaccccccccddddeeeeeeeeeegggggggghhhhiiiiiiiiiijjkkllllllllnnnnnnoooooorrrrrrssssssssttttttuuuuuuuuuuuuwwyyyzzzzzz'''"

FONCTION = f"""
CREATE FUNCTION normaliser_recherche(texte text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
RETURN replace(replace(replace(replace(replace(
  translate(lower(texte), '{ACCENTUES.replace("'", "''")}', '{SANS_ACCENT.replace("'", "''")}'),
  'œ', 'oe'), 'Œ', 'oe'), 'æ', 'ae'), 'Æ', 'ae'), 'ß', 'ss');

COMMENT ON FUNCTION normaliser_recherche(text) IS
  'Recherche insensible à la casse et aux accents (migration 0007, DEC-038).';
"""

INDEX_0007 = """
DROP INDEX ix_client_nom_trgm;
DROP INDEX ix_dossier_numero_trgm;
DROP INDEX ix_catalogue_desig_trgm;
CREATE INDEX ix_client_nom_trgm ON client
  USING gin (entreprise_id, normaliser_recherche(nom_ou_raison_sociale) gin_trgm_ops);
CREATE INDEX ix_dossier_numero_trgm ON dossier_devis
  USING gin (entreprise_id, normaliser_recherche(numero_base) gin_trgm_ops) WHERE numero_base IS NOT NULL;
CREATE INDEX ix_catalogue_desig_trgm ON prestation_catalogue
  USING gin (entreprise_id, normaliser_recherche(designation) gin_trgm_ops) WHERE actif;
"""

# Index du MPD (docs/02_MPD_Base_De_Donnees.sql), recréés à l'identique au downgrade.
INDEX_MPD = """
DROP INDEX ix_client_nom_trgm;
DROP INDEX ix_dossier_numero_trgm;
DROP INDEX ix_catalogue_desig_trgm;
CREATE INDEX ix_client_nom_trgm          ON client USING gin (entreprise_id, lower(nom_ou_raison_sociale) gin_trgm_ops);
CREATE INDEX ix_dossier_numero_trgm      ON dossier_devis USING gin (entreprise_id, lower(numero_base) gin_trgm_ops) WHERE numero_base IS NOT NULL;
CREATE INDEX ix_catalogue_desig_trgm     ON prestation_catalogue USING gin (entreprise_id, lower(designation) gin_trgm_ops) WHERE actif;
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
    _execute_script(FONCTION + INDEX_0007)


def downgrade() -> None:
    _execute_script(INDEX_MPD + "DROP FUNCTION normaliser_recherche(text);\n")
