# ruff: noqa: E501  (script SQL embarqué)
"""Client, type de client et adresse cités dans une dictée — m2_ia / m8_jobs (DEC-049).

L'IA relève dans la dictée le client (« pour M. Garnier »), son type quand il est dit
(particulier ou professionnel) et l'adresse du chantier (doc 04, séquence 2 : « client
détecté »). Ce sont des données personnelles tirées de la transcription : elles sont
conservées sur la demande (`demande_source`, table de m2) et effacées avec le texte par la
purge (US-45, décision du porteur de projet). Ce que l'artisan rattache ou crée à partir
d'elles vit ensuite dans m4 et m5.

* trois colonnes facultatives sur `demande_source`, jamais vides ;
* `effacer_dictee()` (0010) les efface en même temps que l'audio, la transcription ou le
  texte tapé ;
* `backoffice_user` ne les lit pas : ses droits sur `demande_source` sont donnés colonne par
  colonne (0010), aucune n'est ajoutée ici.

Descente : colonnes supprimées (leur contenu est par nature temporaire).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Corps de `effacer_dictee()` (0010), `{efface_cites}` inséré avant chaque RETURN.
EFFACER_DICTEE = """
CREATE OR REPLACE FUNCTION effacer_dictee(p_demande_id uuid)
RETURNS TABLE (audio boolean, transcription boolean, saisie boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_audio boolean; v_transcription boolean;
BEGIN
  SELECT fichier_audio_url IS NOT NULL, transcription_texte IS NOT NULL
    INTO v_audio, v_transcription
    FROM enregistrement_vocal WHERE id = p_demande_id FOR UPDATE;
  IF FOUND THEN
    IF v_audio OR v_transcription THEN
      UPDATE enregistrement_vocal
         SET fichier_audio_url = NULL, transcription_texte = NULL,
             audio_supprime_le = COALESCE(audio_supprime_le, now()),
             transcription_supprimee_le = COALESCE(transcription_supprimee_le, now())
       WHERE id = p_demande_id;
    END IF;{efface_cites}
    RETURN QUERY SELECT v_audio, v_transcription, false;
    RETURN;
  END IF;
  UPDATE saisie_ecrite SET texte_saisi = NULL, texte_supprime_le = now()
   WHERE id = p_demande_id AND texte_saisi IS NOT NULL;
  RETURN QUERY SELECT false, false, FOUND;{efface_cites}
END $$;
"""

EFFACE_CITES = """
    UPDATE demande_source
       SET client_cite = NULL, type_client_cite = NULL, adresse_citee = NULL
     WHERE id = p_demande_id
       AND (client_cite IS NOT NULL OR type_client_cite IS NOT NULL OR adresse_citee IS NOT NULL);"""

MONTEE = """
ALTER TABLE demande_source
  ADD COLUMN client_cite      varchar(255),
  ADD COLUMN type_client_cite varchar(20),
  ADD COLUMN adresse_citee    varchar(500),
  ADD CONSTRAINT ck_demande_client_cite  CHECK (client_cite IS NULL OR btrim(client_cite) <> ''),
  ADD CONSTRAINT ck_demande_type_cite    CHECK (type_client_cite IS NULL OR type_client_cite IN ('PARTICULIER', 'PRO')),
  ADD CONSTRAINT ck_demande_adresse_cite CHECK (adresse_citee IS NULL OR btrim(adresse_citee) <> '');
""" + EFFACER_DICTEE.replace("{efface_cites}", EFFACE_CITES)

DESCENTE = (
    EFFACER_DICTEE.replace("{efface_cites}", "")
    + """
ALTER TABLE demande_source
  DROP CONSTRAINT ck_demande_adresse_cite,
  DROP CONSTRAINT ck_demande_type_cite,
  DROP CONSTRAINT ck_demande_client_cite,
  DROP COLUMN adresse_citee,
  DROP COLUMN type_client_cite,
  DROP COLUMN client_cite;
"""
)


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
    _execute_script(MONTEE)


def downgrade() -> None:
    _execute_script(DESCENTE)
