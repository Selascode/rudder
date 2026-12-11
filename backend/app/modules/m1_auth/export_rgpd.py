"""Construction de l'archive ZIP d'export RGPD (US-46, art. 20 RGPD).

Contient `donnees.json` (structuré, montants en texte Decimal), `catalogue.csv`, `clients.csv`
et `devis.csv` (UTF-8 avec BOM, séparateur « ; », cellules neutralisées contre l'injection de
formule Excel), plus `LISEZMOI.txt`. Aucun secret (mot de passe, jeton) n'y figure.
"""

import csv
import io
import json
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any


def _cellule(valeur: object) -> str:
    """Neutralise l'injection de formule à l'ouverture dans un tableur."""
    texte = "" if valeur is None else str(valeur)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@", "\t", "\r") else texte


def _csv(entetes: Sequence[str], lignes: Sequence[Sequence[object]]) -> bytes:
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow(entetes)
    for ligne in lignes:
        ecrivain.writerow([_cellule(v) for v in ligne])
    return ("\ufeff" + tampon.getvalue()).encode("utf-8")


def construire_archive_rgpd(
    *,
    utilisateur: dict[str, Any],
    entreprise: dict[str, Any],
    consentements: list[dict[str, Any]],
    catalogue: list[dict[str, object]],
    clients: list[dict[str, object]],
    devis: list[dict[str, object]],
    factures: list[dict[str, object]] | None = None,
) -> bytes:
    """Archive ZIP complète des données de l'entreprise (portabilité RGPD, US-46)."""
    horodatage = datetime.now(UTC).isoformat()
    liste_factures = factures or []
    payload = {
        "export_le": horodatage,
        "format": "rudder-export-rgpd-v1",
        "utilisateur": utilisateur,
        "entreprise": entreprise,
        "consentements": consentements,
        "catalogue": catalogue,
        "clients": clients,
        "devis": devis,
        "factures": liste_factures,
    }

    catalogue_csv = _csv(
        [
            "id",
            "designation",
            "type_ligne",
            "unite",
            "prix_unitaire_ht",
            "prix_a_confirmer",
            "metier",
            "actif",
            "alias",
            "created_at",
        ],
        [
            [
                p["id"],
                p["designation"],
                p["type_ligne"],
                p["unite"],
                p["prix_unitaire_ht"],
                p["prix_a_confirmer"],
                p.get("metier"),
                p["actif"],
                ", ".join(p["alias"]) if isinstance(p["alias"], list) else "",
                p["created_at"],
            ]
            for p in catalogue
        ],
    )

    clients_csv = _csv(
        [
            "id",
            "nom_ou_raison_sociale",
            "type_client",
            "siret",
            "email",
            "telephone",
            "adresse_facturation",
            "actif",
            "nb_chantiers",
            "created_at",
        ],
        [
            [
                c["id"],
                c["nom_ou_raison_sociale"],
                c["type_client"],
                c["siret"],
                c["email"],
                c["telephone"],
                c["adresse_facturation"],
                c["actif"],
                len(c["chantiers"]) if isinstance(c["chantiers"], list) else 0,
                c["created_at"],
            ]
            for c in clients
        ],
    )

    devis_csv = _csv(
        [
            "id",
            "numero",
            "numero_version",
            "statut",
            "mode_creation",
            "objet",
            "date_emission",
            "date_validite",
            "total_ht",
            "total_tva",
            "total_ttc",
            "nb_lignes",
            "created_at",
        ],
        [
            [
                d["id"],
                d["numero"],
                d["numero_version"],
                d["statut"],
                d["mode_creation"],
                d["objet"],
                d["date_emission"],
                d["date_validite"],
                d["total_ht"],
                d["total_tva"],
                d["total_ttc"],
                len(d["lignes"]) if isinstance(d["lignes"], list) else 0,
                d["created_at"],
            ]
            for d in devis
        ],
    )

    factures_csv = _csv(
        [
            "id",
            "numero",
            "type_facture",
            "statut",
            "objet",
            "date_emission",
            "date_echeance",
            "total_ht",
            "total_tva",
            "total_ttc",
            "montant_regle_ttc",
            "pdp_statut",
            "created_at",
        ],
        [
            [
                f["id"],
                f["numero"],
                f["type_facture"],
                f["statut"],
                f["objet"],
                f["date_emission"],
                f["date_echeance"],
                f["total_ht"],
                f["total_tva"],
                f["total_ttc"],
                f["montant_regle_ttc"],
                f["pdp_statut"],
                f["created_at"],
            ]
            for f in liste_factures
        ],
    )

    lisezmoi = (
        "Export de vos données Rudder (droit à la portabilité — art. 20 RGPD)\n"
        f"Généré le : {horodatage}\n\n"
        "Contenu de cette archive :\n"
        "- donnees.json  : ensemble structuré (compte, entreprise, consentements, catalogue,\n"
        "                  clients et chantiers, devis et factures)\n"
        "- catalogue.csv : vos prestations (ouvrable dans Excel / LibreOffice)\n"
        "- clients.csv   : vos clients\n"
        "- devis.csv     : vos devis et leurs totaux\n"
        "- factures.csv  : vos factures, avoirs et règlements\n\n"
        "Note : les audios et transcriptions de dictées sont effacés automatiquement sous 7 jours\n"
        "et ne figurent pas dans cet export. En cas de clôture de compte, les devis validés ou\n"
        "envoyés et les factures restent conservés selon les obligations comptables (10 ans).\n"
    ).encode()

    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("donnees.json", json.dumps(payload, ensure_ascii=False, indent=2))
        zf.writestr("catalogue.csv", catalogue_csv)
        zf.writestr("clients.csv", clients_csv)
        zf.writestr("devis.csv", devis_csv)
        zf.writestr("factures.csv", factures_csv)
        zf.writestr("LISEZMOI.txt", lisezmoi)
    return tampon.getvalue()
