"""Rendu HTML + PDF des factures/avoirs via WeasyPrint (anti-SSRF) + Factur-X."""

from collections.abc import Mapping
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, Final

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.modules.m6_documents.rendu import (
    FORMES_SOCIETE_SANS_CAPITAL,
    LogoIntegre,
    _polices_css,
    date_fr,
    euros,
    initiales,
    nombre,
    rendre_pdf,
    taux,
    type_ligne,
    unite,
)
from app.modules.m10_facturation.facturx import (
    FactureDoc,
    assembler_pdf_facturx,
    generer_xml_facturx,
)

_DOSSIER: Final = Path(__file__).parent
_TITRES: Final = {
    "FINALE": "FACTURE",
    "SOLDE": "FACTURE DE SOLDE",
    "INTERMEDIAIRE": "FACTURE INTERMÉDIAIRE",
    "ACOMPTE": "FACTURE D'ACOMPTE",
    "AVOIR": "AVOIR",
}

_CLES_ENTREPRISE: Final = (
    "nom_commercial", "forme_juridique", "capital_social", "siret", "immatriculation_registre",
    "code_ape", "numero_tva_intracom", "adresse_siege", "email_contact", "telephone_contact",
    "iban_rib", "logo_url", "regime_tva", "mediateur_consommation",
    "soumis_decennale", "decennale_assureur", "decennale_assureur_adresse", "decennale_numero",
    "decennale_zone", "decennale_date_validite",
)  # fmt: skip
_CLES_CLIENT: Final = ("nom_ou_raison_sociale", "type_client", "siret", "adresse_facturation")
_CLES_CHANTIER: Final = ("libelle", "adresse_chantier")


def _complet(valeur: Any, cles: tuple[str, ...]) -> dict[str, Any]:
    source = valeur if isinstance(valeur, Mapping) else {}
    return {cle: source.get(cle) for cle in cles}


@cache
def _environnement() -> Environment:
    env = Environment(
        loader=FileSystemLoader(_DOSSIER / "gabarits"),
        autoescape=select_autoescape(["html"]),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update(
        euros=euros, nombre=nombre, taux=taux, date_fr=date_fr, unite=unite, type_ligne=type_ligne
    )
    return env


def rendre_html_facture(facture: FactureDoc, logo: LogoIntegre | None) -> str:
    ent = _complet(facture.snapshot.get("entreprise"), _CLES_ENTREPRISE)
    cli = _complet(facture.snapshot.get("client"), _CLES_CLIENT)
    ch = facture.snapshot.get("chantier")
    forme = ent.get("forme_juridique") or ""
    reste = max(Decimal("0.00"), facture.total_ttc - facture.montant_regle_ttc)
    return (
        _environnement()
        .get_template("facture.html")
        .render(
            facture=facture,
            titre_doc=_TITRES.get(facture.type_facture, "FACTURE"),
            entreprise=ent,
            client=cli,
            chantier=_complet(ch, _CLES_CHANTIER) if ch else None,
            particulier=cli.get("type_client") == "PARTICULIER",
            franchise=ent.get("regime_tva") == "FRANCHISE_BASE",
            avec_capital=forme not in FORMES_SOCIETE_SANS_CAPITAL
            and ent.get("capital_social") is not None,
            initiales=initiales(ent.get("nom_commercial")),
            logo=logo.data_uri if logo else None,
            reste_a_payer=reste,
            polices=_polices_css(),
        )
    )


def rendre_facturx_complet(facture: FactureDoc, logo: LogoIntegre | None) -> tuple[bytes, bytes]:
    """Génère (pdf_facturx, xml_cii) prêts pour S3, email client et dépôt PDP."""
    html = rendre_html_facture(facture, logo)
    pdf_visuel = rendre_pdf(html)
    xml_bytes = generer_xml_facturx(facture)
    pdf_hybride = assembler_pdf_facturx(pdf_visuel, xml_bytes, facture.numero)
    return pdf_hybride, xml_bytes
