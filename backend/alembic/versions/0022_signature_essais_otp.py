"""Signature : essais de code réellement comptés, cinq codes par heure au plus (DEC-071).

Dans la 0017, un code faux incrémentait `tentatives` puis levait une erreur : la transaction
annulée effaçait l'incrément, et la limite de cinq essais n'était jamais atteinte. La fonction
renvoie désormais une ligne sans `signature_id`, que l'API refuse APRÈS le COMMIT.
Les deux fonctions sont relues depuis la 0017 (figée) ; `CREATE OR REPLACE` garde les droits.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-13
"""

import re
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MIGRATION_0017 = (
    Path(__file__).resolve().with_name("0017_v2_equipe_avenants_relances_signature.py")
)

_CODE_FAUX = (
    "    RAISE EXCEPTION 'Code de vérification incorrect.' USING ERRCODE = 'check_violation';\n"
)
_CODE_FAUX_COMPTE = """\
    -- Pas de RAISE : il annulerait l'incrément. Ligne sans signature_id = code refusé.
    RETURN QUERY SELECT NULL::uuid, v_d.id, v_d.entreprise_id, NULL::varchar, NULL::text,
      NULL::text, NULL::text, NULL::text, NULL::timestamptz, NULL::text, NULL::timestamptz;
    RETURN;
"""

_INSERTION = "  INSERT INTO signature_otp (entreprise_id,"
_PLAFOND = """\
  IF (SELECT count(*) FROM signature_otp o
       WHERE o.lien_partage_id = v_p.id AND o.created_at > now() - interval '1 hour') >= 5 THEN
    RAISE EXCEPTION 'Trop de codes demandés. Réessayez dans une heure.' USING ERRCODE = 'check_violation';
  END IF;

"""  # noqa: E501


def _fonction_0017(nom: str) -> str:
    trouve = re.search(
        rf"^CREATE OR REPLACE FUNCTION {nom}\(.*?^END \$\$;",
        _MIGRATION_0017.read_text(encoding="utf-8"),
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"{nom} introuvable dans {_MIGRATION_0017.name}")
    return trouve.group(0)


def _remplacer(nom: str, cible: str, remplacement: str) -> str:
    fonction = _fonction_0017(nom)
    if fonction.count(cible) != 1:
        raise RuntimeError(f"Passage à remplacer introuvable dans {nom} (0017)")
    return fonction.replace(cible, remplacement)


def _executer(sql: str) -> None:
    # `:` du SQL (`%ROWTYPE := `, `::uuid`) : texte brut, jamais des paramètres liés.
    op.get_bind().exec_driver_sql(sql)


def upgrade() -> None:
    _executer(_remplacer("valider_otp_et_signer_devis", _CODE_FAUX, _CODE_FAUX_COMPTE))
    _executer(_remplacer("creer_otp_signature", _INSERTION, _PLAFOND + _INSERTION))


def downgrade() -> None:
    _executer(_fonction_0017("valider_otp_et_signer_devis"))
    _executer(_fonction_0017("creer_otp_signature"))
