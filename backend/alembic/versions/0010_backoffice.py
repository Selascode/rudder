# ruff: noqa: E501  (script SQL embarqué)
"""Back-office M7 : comptes de l'équipe, verrou du contenu métier — m7_backoffice (DEC-046).

1. `membre_equipe` : comptes de l'équipe Rudder (mot de passe Argon2 + secret TOTP, MFA
   obligatoire). Table hors tenant (aucun `entreprise_id` : l'équipe n'appartient à aucune
   entreprise), RLS ENABLE + FORCE, accessible au seul `backoffice_user` ; aucun droit pour
   `app_user` ni `auth_user`.
2. `journal_administration` : une action de l'équipe nomme toujours son auteur
   (`acteur_id` obligatoire quand `acteur_type = 'EQUIPE'`).
3. Verrou du contenu métier (décision du porteur de projet) : le MPD donne à
   `backoffice_user` tous les droits sur toutes les tables (politiques `USING (true)`). Ici,
   sur les tables qui portent un contenu de l'artisan ou de ses clients, la lecture est
   ramenée aux identifiants, statuts, dates et indicateurs nécessaires aux comptages (M7) et
   à la purge (M8) ; écriture retirée. Secrets (empreintes de mot de passe et de jetons)
   illisibles aussi. Le catalogue (`prestation_catalogue`, `alias_prestation`), le profil
   `entreprise` et l'identité du titulaire du compte (`utilisateur` hors empreinte) restent
   lisibles : l'équipe les saisit pour le pilote (US-47).
4. La purge M8 ne lit plus le texte des dictées : deux fonctions SECURITY DEFINER
   (`dictees_a_purger`, `effacer_dictee`) ne rendent que des booléens ; `comptes_en_attente`
   dit quels pilotes n'ont pas encore choisi leur mot de passe, sans lire son empreinte.
   EXECUTE réservé à `backoffice_user`.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Colonnes encore lisibles par backoffice_user, table par table. Toute autre colonne (texte
# saisi par l'artisan, données de ses clients, montants, secrets) devient illisible.
LECTURE_BACKOFFICE: dict[str, tuple[str, ...]] = {
    "client": ("id", "entreprise_id", "type_client", "actif", "created_at"),
    "chantier": ("id", "entreprise_id", "client_id", "actif", "created_at"),
    "devis": (
        "id", "entreprise_id", "dossier_id", "numero_version", "type_devis", "devis_principal_id",
        "client_id", "chantier_id", "demande_source_id", "statut", "mode_creation",
        "date_emission", "date_validite", "valide_le", "envoye_le", "reponse_client_le",
        "archive_le", "created_at",
    ),
    "ligne_devis": ("id", "entreprise_id", "devis_id", "prix_a_renseigner", "faible_confiance_ia"),
    "devis_total_tva": ("devis_id", "entreprise_id"),
    "piece_jointe_note": (
        "id", "entreprise_id", "client_id", "chantier_id", "devis_id", "type_element",
        "taille_octets", "created_at",
    ),
    "envoi_devis": ("id", "entreprise_id", "devis_id", "utilisateur_id", "canal", "statut_envoi", "horodatage"),
    "lien_partage_devis": (
        "id", "entreprise_id", "devis_id", "expire_le", "revoque_le", "nb_consultations", "created_at",
    ),
    "demande_source": (
        "id", "entreprise_id", "utilisateur_id", "type_source", "statut", "nb_tentatives",
        "created_at", "updated_at",
    ),
    # fichier_audio_url : clé S3 (« audios/{entreprise}/{uuid}.ext »), lue par la purge des
    # objets orphelins ; le texte reste illisible.
    "enregistrement_vocal": (
        "id", "entreprise_id", "type_source", "fichier_audio_url", "duree_secondes",
        "date_suppression_prevue", "audio_supprime_le", "transcription_supprimee_le",
    ),
    "saisie_ecrite": ("id", "entreprise_id", "type_source", "date_suppression_prevue", "texte_supprime_le"),
    "signalement_ia": ("id", "entreprise_id", "demande_source_id", "created_at"),
}

# Secrets : colonne retirée de la lecture, écriture conservée (création du compte pilote et de
# son jeton d'activation, révocation des sessions).
SECRETS_BACKOFFICE: dict[str, tuple[str, ...]] = {
    "utilisateur": ("id", "entreprise_id", "nom", "prenom", "email", "email_verifie", "role", "supprime_le", "created_at"),
    "jeton_authentification": ("id", "entreprise_id", "utilisateur_id", "type_jeton", "expire_le", "consomme_le", "created_at"),
    "session_auth": ("id", "entreprise_id", "utilisateur_id", "expire_le", "revoque_le", "remplace_le", "created_at"),
    "consentement_utilisateur": (
        "id", "entreprise_id", "utilisateur_id", "type_consentement", "version_document", "accepte_le", "revoque_le",
    ),
}


def _verrou() -> str:
    ordres = []
    for table, colonnes in LECTURE_BACKOFFICE.items():
        ordres.append(f"REVOKE ALL ON {table} FROM backoffice_user;")
        ordres.append(f"GRANT SELECT ({', '.join(colonnes)}) ON {table} TO backoffice_user;")
    for table, colonnes in SECRETS_BACKOFFICE.items():
        ordres.append(f"REVOKE SELECT ON {table} FROM backoffice_user;")
        ordres.append(f"GRANT SELECT ({', '.join(colonnes)}) ON {table} TO backoffice_user;")
    return "\n".join(ordres)


def _deverrou() -> str:
    ordres = []
    for table in (*LECTURE_BACKOFFICE, *SECRETS_BACKOFFICE):
        # Les GRANT par colonne se retirent colonne par colonne ; REVOKE ALL les couvre.
        ordres.append(f"REVOKE ALL ON {table} FROM backoffice_user;")
        ordres.append(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO backoffice_user;")
    return "\n".join(ordres)


MONTEE = """
CREATE TABLE membre_equipe (
  id                      uuid PRIMARY KEY DEFAULT uuid_v7(),
  email                   varchar(255) NOT NULL,
  nom_affiche             varchar(100) NOT NULL,
  password_hash           varchar(255) NOT NULL,
  totp_secret             varchar(64)  NOT NULL,
  -- Dernier pas TOTP accepté : un code déjà utilisé est refusé (rejeu).
  dernier_pas_totp        bigint,
  actif                   boolean NOT NULL DEFAULT true,
  derniere_connexion_le   timestamptz,
  created_at              timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_membre_email CHECK (btrim(email) <> ''),
  CONSTRAINT ck_membre_nom   CHECK (btrim(nom_affiche) <> '')
);
CREATE UNIQUE INDEX uq_membre_equipe_email ON membre_equipe (lower(email));

ALTER TABLE membre_equipe ENABLE ROW LEVEL SECURITY;
ALTER TABLE membre_equipe FORCE ROW LEVEL SECURITY;
CREATE POLICY backoffice_access ON membre_equipe FOR ALL TO backoffice_user
  USING (true) WITH CHECK (true);
DO $$ BEGIN
  EXECUTE format('CREATE POLICY owner_access ON membre_equipe FOR ALL TO %I USING (true) WITH CHECK (true)', current_user);
END $$;
REVOKE ALL ON membre_equipe FROM PUBLIC, app_user, auth_user;
GRANT SELECT, INSERT, UPDATE ON membre_equipe TO backoffice_user;

ALTER TABLE journal_administration
  ADD CONSTRAINT ck_admin_equipe_nommee CHECK (acteur_type <> 'EQUIPE' OR acteur_id IS NOT NULL);

-- Purge M8 sans lecture du texte des dictées (booléens seulement).
CREATE FUNCTION dictees_a_purger(p_apres uuid, p_limite integer, p_entreprise_id uuid)
RETURNS TABLE (demande_id uuid, entreprise_id uuid, type_source varchar, statut varchar,
               echeance timestamptz, cle_audio varchar, texte_present boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT d.id, d.entreprise_id, d.type_source, d.statut, c.echeance, c.cle_audio, c.texte_present
    FROM (
          SELECT v.id, v.date_suppression_prevue AS echeance, v.fichier_audio_url AS cle_audio,
                 v.transcription_texte IS NOT NULL AS texte_present
            FROM enregistrement_vocal v
           WHERE v.fichier_audio_url IS NOT NULL OR v.transcription_texte IS NOT NULL
          UNION ALL
          SELECT e.id, e.date_suppression_prevue, NULL, true
            FROM saisie_ecrite e
           WHERE e.texte_saisi IS NOT NULL
         ) c
    JOIN demande_source d ON d.id = c.id
   WHERE (p_apres IS NULL OR d.id > p_apres)
     AND (p_entreprise_id IS NULL OR d.entreprise_id = p_entreprise_id)
   ORDER BY d.id
   LIMIT p_limite;
$$;

CREATE FUNCTION effacer_dictee(p_demande_id uuid)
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
    END IF;
    RETURN QUERY SELECT v_audio, v_transcription, false;
    RETURN;
  END IF;
  UPDATE saisie_ecrite SET texte_saisi = NULL, texte_supprime_le = now()
   WHERE id = p_demande_id AND texte_saisi IS NOT NULL;
  RETURN QUERY SELECT false, false, FOUND;
END $$;

-- Compte pilote encore sans mot de passe (doc 04 flux 8), sans lire l'empreinte.
CREATE FUNCTION comptes_en_attente(p_entreprises uuid[])
RETURNS TABLE (entreprise_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT DISTINCT u.entreprise_id FROM utilisateur u
   WHERE u.entreprise_id = ANY(p_entreprises)
     AND u.supprime_le IS NULL
     AND u.password_hash = 'PENDING_ACTIVATION';
$$;
REVOKE ALL ON FUNCTION comptes_en_attente(uuid[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION comptes_en_attente(uuid[]) TO backoffice_user;

REVOKE ALL ON FUNCTION dictees_a_purger(uuid, integer, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION effacer_dictee(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dictees_a_purger(uuid, integer, uuid) TO backoffice_user;
GRANT EXECUTE ON FUNCTION effacer_dictee(uuid) TO backoffice_user;
"""

DESCENTE = """
DROP FUNCTION comptes_en_attente(uuid[]);
DROP FUNCTION effacer_dictee(uuid);
DROP FUNCTION dictees_a_purger(uuid, integer, uuid);
ALTER TABLE journal_administration DROP CONSTRAINT ck_admin_equipe_nommee;
DROP TABLE membre_equipe;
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
    _execute_script(MONTEE + _verrou())


def downgrade() -> None:
    _execute_script(_deverrou() + DESCENTE)
