# ruff: noqa: E501  (script SQL embarqué)
"""Code APE et date de validité de la décennale sur `entreprise` — m1_auth (cf. DEC-018).

1. Colonnes facultatives (le MPD n'est jamais modifié) :
   - `code_ape` : code NAF rév. 2 (« 4322A »), contrainte `ck_entreprise_code_ape` ;
   - `decennale_date_validite` : fin de validité de l'attestation décennale (« Valable jusqu'au »).
   `profil_complet` (colonne générée du MPD) n'en dépend pas : ces champs restent optionnels.
2. `GRANT UPDATE` par colonne à `app_user` (modifiables via `PATCH /entreprise`). La lecture
   est couverte par le `GRANT SELECT` de table du MPD ; RLS et FORCE ne changent pas.
3. `valider_devis` redéfinie : `snapshot_legal.entreprise` fige aussi `code_ape` et
   `decennale_date_validite` (l'adresse de l'assureur y figurait déjà). Seules ces deux clés
   diffèrent de la version du MPD ; `CREATE OR REPLACE` conserve propriétaire et droits.

Downgrade : restaure `valider_devis` à l'identique depuis la copie figée du MPD
(`alembic/sql/0001_mpd_v2.sql`, DEC-003), puis supprime le droit et les colonnes.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02
"""

import re
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MPD_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "0001_mpd_v2.sql"

_COLONNES = """
ALTER TABLE entreprise
  ADD COLUMN code_ape                varchar(5),
  ADD COLUMN decennale_date_validite date,
  ADD CONSTRAINT ck_entreprise_code_ape CHECK (code_ape IS NULL OR code_ape ~ '^[0-9]{4}[A-Z]$');

GRANT UPDATE (code_ape, decennale_date_validite) ON entreprise TO app_user;
"""

_VALIDER_DEVIS = r"""
CREATE OR REPLACE FUNCTION valider_devis(p_devis_id uuid) RETURNS devis
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id        uuid := app_entreprise_id();
  d               devis%ROWTYPE;
  v_date_emission date;
  v_date_validite date;
  v_annee         integer;
  v_seq           integer;
  v_num_base      varchar(50);
  v_num_complet   varchar(60);
  v_snapshot      jsonb;
BEGIN
  IF v_ent_id IS NULL THEN
    RAISE EXCEPTION 'Contexte app.entreprise_id manquant' USING ERRCODE = 'insufficient_privilege';
  END IF;

  SELECT * INTO d FROM devis
   WHERE id = p_devis_id AND entreprise_id = v_ent_id
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Devis introuvable';
  END IF;
  IF d.statut <> 'A_VALIDER' THEN
    RAISE EXCEPTION 'Le devis doit être A_VALIDER (statut actuel : %)', d.statut
      USING ERRCODE = 'check_violation';
  END IF;

  v_date_emission := COALESCE(d.date_emission, (now() AT TIME ZONE 'Europe/Paris')::date);
  v_date_validite := COALESCE(d.date_validite, v_date_emission + d.duree_validite_jours);
  v_annee         := extract(year FROM v_date_emission)::integer;

  -- Numérotation sans trou, attribuée une seule fois par dossier (RG_04)
  SELECT numero_base INTO v_num_base FROM dossier_devis
   WHERE id = d.dossier_id AND entreprise_id = v_ent_id
   FOR UPDATE;

  IF v_num_base IS NULL THEN
    INSERT INTO compteur_numerotation (entreprise_id, type_document, annee, derniere_valeur)
    VALUES (v_ent_id, 'DEVIS', v_annee, 1)
    ON CONFLICT (entreprise_id, type_document, annee)
    DO UPDATE SET derniere_valeur = compteur_numerotation.derniere_valeur + 1
    RETURNING derniere_valeur INTO v_seq;

    v_num_base := format('D-%s-%s', v_annee, lpad(v_seq::text, 3, '0'));
    UPDATE dossier_devis SET numero_base = v_num_base
     WHERE id = d.dossier_id AND entreprise_id = v_ent_id;
  END IF;

  v_num_complet := CASE WHEN d.numero_version > 1
                        THEN format('%s-V%s', v_num_base, d.numero_version)
                        ELSE v_num_base END;

  SELECT jsonb_build_object(
           'numero_devis', v_num_complet,
           'entreprise', jsonb_build_object(
             'nom_commercial', e.nom_commercial,
             'forme_juridique', e.forme_juridique,
             'capital_social', e.capital_social,
             'siret', e.siret,
             'immatriculation_registre', e.immatriculation_registre,
             'code_ape', e.code_ape,
             'numero_tva_intracom', e.numero_tva_intracom,
             'adresse_siege', e.adresse_siege,
             'email_contact', e.email_contact,
             'telephone_contact', e.telephone_contact,
             'iban_rib', e.iban_rib,
             'logo_url', e.logo_url,
             'soumis_decennale', e.soumis_decennale,
             'decennale_assureur', e.decennale_assureur,
             'decennale_assureur_adresse', e.decennale_assureur_adresse,
             'decennale_numero', e.decennale_numero,
             'decennale_zone', e.decennale_zone,
             'decennale_date_validite', e.decennale_date_validite,
             'regime_tva', e.regime_tva,
             'mention_tva_legale', CASE WHEN e.regime_tva = 'FRANCHISE_BASE'
                                        THEN 'TVA non applicable, art. 293 B du CGI' ELSE NULL END,
             'mediateur_consommation', e.mediateur_consommation),
           'client', jsonb_build_object(
             'nom_ou_raison_sociale', c.nom_ou_raison_sociale,
             'type_client', c.type_client,
             'siret', c.siret,
             'email', c.email,
             'telephone', c.telephone,
             'adresse_facturation', c.adresse_facturation),
           'chantier', CASE WHEN ch.id IS NULL THEN NULL
                            ELSE jsonb_build_object('libelle', ch.libelle, 'adresse_chantier', ch.adresse_chantier) END,
           'conditions_paiement', COALESCE(d.conditions_paiement, e.conditions_paiement_defaut),
           'penalites_retard', COALESCE(d.penalites_retard, e.penalites_retard_defaut),
           'mention_dechets', COALESCE(d.mention_dechets, e.mention_dechets_defaut),
           'fige_le', now())
    INTO v_snapshot
    FROM entreprise e
    LEFT JOIN client c    ON c.id  = d.client_id   AND c.entreprise_id  = v_ent_id
    LEFT JOIN chantier ch ON ch.id = d.chantier_id AND ch.entreprise_id = v_ent_id
   WHERE e.id = v_ent_id;

  UPDATE devis
     SET statut              = 'VALIDE',
         date_emission       = v_date_emission,
         date_validite       = v_date_validite,
         snapshot_legal      = v_snapshot,
         conditions_paiement = COALESCE(d.conditions_paiement, v_snapshot ->> 'conditions_paiement'),
         penalites_retard    = COALESCE(d.penalites_retard,    v_snapshot ->> 'penalites_retard'),
         mention_dechets     = COALESCE(d.mention_dechets,     v_snapshot ->> 'mention_dechets')
   WHERE id = p_devis_id AND entreprise_id = v_ent_id
   RETURNING * INTO d;

  RETURN d;
END $$;

"""


def _valider_devis_du_mpd() -> str:
    """Définition d'origine de `valider_devis`, extraite de la copie figée du MPD."""
    sql = MPD_SQL_PATH.read_text(encoding="utf-8")
    trouve = re.search(
        r"^CREATE OR REPLACE FUNCTION valider_devis\(p_devis_id uuid\).*?^END \$\$;",
        sql,
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"valider_devis introuvable dans {MPD_SQL_PATH.name}")
    return trouve.group(0)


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
    _execute_script(_COLONNES + _VALIDER_DEVIS)


def downgrade() -> None:
    # La fonction d'origine d'abord : elle ne référence plus les colonnes supprimées ensuite.
    _execute_script(
        _valider_devis_du_mpd()
        + """
REVOKE UPDATE (code_ape, decennale_date_validite) ON entreprise FROM app_user;
ALTER TABLE entreprise
  DROP CONSTRAINT ck_entreprise_code_ape,
  DROP COLUMN decennale_date_validite,
  DROP COLUMN code_ape;
"""
    )
