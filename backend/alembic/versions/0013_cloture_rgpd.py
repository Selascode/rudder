# ruff: noqa: E501  (script SQL embarqué)
"""Clôture et anonymisation RGPD complètes (US-46) — m1_auth / m7_backoffice.

1. Complète `cloturer_et_anonymiser_compte(uuid, uuid)` du MPD (0001) :
   - refuse la clôture si l'entreprise est déjà `CLOTURE` (`check_violation`) ;
   - purge aussi `saisie_ecrite` (0009) et les éléments cités de `demande_source` (0011) ;
   - révoque toutes les `session_auth` actives (0002).
2. Ajoute `cloturer_compte_equipe(uuid, uuid, text)` (backoffice_user seul) : même clôture
   atomique avec motif interne journalisé dans `journal_administration`.
3. Ajoute `cloturer_mon_compte()` (app_user seul) : clôture par le propriétaire authentifié
   de son propre compte (`app_entreprise_id()` / `app_utilisateur_id()`), jamais d'une autre
   entreprise ; journalisé sous `acteur_type = 'UTILISATEUR'`.

Les devis validés / envoyés et `journal_audit` restent conservés (art. L.123-22 C. com.,
obligation légale 10 ans) ; les objets S3 `medias/{eid}/` (logos) et `audios/{eid}/` sont
purgés par le service Python.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CORPS_PURGE_ET_ANONYMISATION = """
  SELECT statut_abonnement INTO v_statut FROM entreprise WHERE id = {eid} FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Entreprise introuvable'; END IF;
  IF v_statut = 'CLOTURE' THEN
    RAISE EXCEPTION 'Compte déjà clôturé' USING ERRCODE = 'check_violation';
  END IF;

  -- 1. Purge immédiate des vocaux, transcriptions, saisies écrites et éléments cités
  UPDATE enregistrement_vocal
     SET fichier_audio_url = NULL,
         transcription_texte = NULL,
         audio_supprime_le = COALESCE(audio_supprime_le, now()),
         transcription_supprimee_le = COALESCE(transcription_supprimee_le, now())
   WHERE entreprise_id = {eid};

  UPDATE saisie_ecrite
     SET texte_saisi = NULL,
         texte_supprime_le = COALESCE(texte_supprime_le, now())
   WHERE entreprise_id = {eid} AND texte_saisi IS NOT NULL;

  UPDATE demande_source
     SET client_cite = NULL,
         type_client_cite = NULL,
         adresse_citee = NULL
   WHERE entreprise_id = {eid}
     AND (client_cite IS NOT NULL OR type_client_cite IS NOT NULL OR adresse_citee IS NOT NULL);

  -- 2. Suppression physique des brouillons non validés, révocation des liens et sessions
  DELETE FROM devis WHERE entreprise_id = {eid} AND statut IN ('BROUILLON', 'A_VALIDER');
  UPDATE lien_partage_devis SET revoque_le = now()
   WHERE entreprise_id = {eid} AND revoque_le IS NULL;
  DELETE FROM jeton_authentification WHERE entreprise_id = {eid};
  UPDATE session_auth SET revoque_le = now()
   WHERE entreprise_id = {eid} AND revoque_le IS NULL;

  -- 3. Anonymisation des comptes utilisateurs (libère l'email pour réinscription)
  UPDATE utilisateur
     SET nom = NULL,
         prenom = NULL,
         email = format('deleted-%s@anonymized.local', id),
         password_hash = 'ANONYMIZED',
         notifications_email_actives = false,
         supprime_le = now()
   WHERE entreprise_id = {eid} AND supprime_le IS NULL;

  -- 4. Clôture de l'entreprise (libère l'unicité SIRET via index partiel)
  UPDATE entreprise
     SET statut_abonnement = 'CLOTURE',
         cloture_le = now(),
         iban_rib = NULL,
         email_contact = NULL,
         telephone_contact = NULL,
         logo_url = NULL
   WHERE id = {eid};
"""

MONTEE = f"""
CREATE OR REPLACE FUNCTION cloturer_et_anonymiser_compte(
  p_entreprise_id uuid,
  p_acteur_id uuid DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_statut varchar(20);
BEGIN
{_CORPS_PURGE_ET_ANONYMISATION.format(eid="p_entreprise_id")}
  INSERT INTO journal_administration (entreprise_id, acteur_type, acteur_id, action, details)
  VALUES (p_entreprise_id,
          CASE WHEN p_acteur_id IS NULL THEN 'SYSTEME' ELSE 'EQUIPE' END,
          p_acteur_id, 'CLOTURE_ANONYMISATION_RGPD',
          jsonb_build_object('horodatage', now()));
END $$;

CREATE OR REPLACE FUNCTION cloturer_compte_equipe(
  p_entreprise_id uuid,
  p_acteur_id uuid,
  p_motif text
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_statut varchar(20);
BEGIN
  IF p_acteur_id IS NULL THEN
    RAISE EXCEPTION 'Membre d''équipe obligatoire' USING ERRCODE = 'check_violation';
  END IF;
  IF NULLIF(btrim(COALESCE(p_motif, '')), '') IS NULL THEN
    RAISE EXCEPTION 'Motif de clôture obligatoire' USING ERRCODE = 'check_violation';
  END IF;
{_CORPS_PURGE_ET_ANONYMISATION.format(eid="p_entreprise_id")}
  INSERT INTO journal_administration (entreprise_id, acteur_type, acteur_id, action, details)
  VALUES (p_entreprise_id, 'EQUIPE', p_acteur_id, 'CLOTURE_ANONYMISATION_RGPD',
          jsonb_build_object('horodatage', now(), 'motif', btrim(p_motif)));
END $$;

CREATE OR REPLACE FUNCTION cloturer_mon_compte()
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_eid    uuid := app_entreprise_id();
  v_uid    uuid := app_utilisateur_id();
  v_role   varchar(20);
  v_statut varchar(20);
BEGIN
  IF v_eid IS NULL OR v_uid IS NULL THEN
    RAISE EXCEPTION 'Contexte tenant requis' USING ERRCODE = 'insufficient_privilege';
  END IF;
  SELECT role INTO v_role FROM utilisateur
   WHERE id = v_uid AND entreprise_id = v_eid AND supprime_le IS NULL;
  IF NOT FOUND OR v_role <> 'PROPRIETAIRE' THEN
    RAISE EXCEPTION 'Réservé au propriétaire du compte' USING ERRCODE = 'insufficient_privilege';
  END IF;
{_CORPS_PURGE_ET_ANONYMISATION.format(eid="v_eid")}
  INSERT INTO journal_administration (entreprise_id, acteur_type, acteur_id, action, details)
  VALUES (v_eid, 'UTILISATEUR', v_uid, 'CLOTURE_ANONYMISATION_RGPD',
          jsonb_build_object('horodatage', now(), 'origine', 'demande_artisan'));
END $$;

REVOKE ALL ON FUNCTION cloturer_compte_equipe(uuid, uuid, text) FROM PUBLIC, app_user, auth_user;
GRANT EXECUTE ON FUNCTION cloturer_compte_equipe(uuid, uuid, text) TO backoffice_user;

REVOKE ALL ON FUNCTION cloturer_mon_compte() FROM PUBLIC, auth_user, backoffice_user;
GRANT EXECUTE ON FUNCTION cloturer_mon_compte() TO app_user;
"""

DESCENTE = """
DROP FUNCTION IF EXISTS cloturer_mon_compte();
DROP FUNCTION IF EXISTS cloturer_compte_equipe(uuid, uuid, text);

CREATE OR REPLACE FUNCTION cloturer_et_anonymiser_compte(
  p_entreprise_id uuid,
  p_acteur_id uuid DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM 1 FROM entreprise WHERE id = p_entreprise_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Entreprise introuvable'; END IF;

  UPDATE enregistrement_vocal
     SET fichier_audio_url = NULL,
         transcription_texte = NULL,
         audio_supprime_le = COALESCE(audio_supprime_le, now()),
         transcription_supprimee_le = COALESCE(transcription_supprimee_le, now())
   WHERE entreprise_id = p_entreprise_id;

  DELETE FROM devis WHERE entreprise_id = p_entreprise_id AND statut IN ('BROUILLON', 'A_VALIDER');
  UPDATE lien_partage_devis SET revoque_le = now()
   WHERE entreprise_id = p_entreprise_id AND revoque_le IS NULL;
  DELETE FROM jeton_authentification WHERE entreprise_id = p_entreprise_id;

  UPDATE utilisateur
     SET nom = NULL,
         prenom = NULL,
         email = format('deleted-%s@anonymized.local', id),
         password_hash = 'ANONYMIZED',
         supprime_le = now()
   WHERE entreprise_id = p_entreprise_id AND supprime_le IS NULL;

  UPDATE entreprise
     SET statut_abonnement = 'CLOTURE',
         cloture_le = now(),
         iban_rib = NULL,
         email_contact = NULL,
         telephone_contact = NULL,
         logo_url = NULL
   WHERE id = p_entreprise_id;

  INSERT INTO journal_administration (entreprise_id, acteur_type, acteur_id, action, details)
  VALUES (p_entreprise_id,
          CASE WHEN p_acteur_id IS NULL THEN 'SYSTEME' ELSE 'EQUIPE' END,
          p_acteur_id, 'CLOTURE_ANONYMISATION_RGPD',
          jsonb_build_object('horodatage', now()));
END $$;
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
    _execute_script(MONTEE)


def downgrade() -> None:
    _execute_script(DESCENTE)
