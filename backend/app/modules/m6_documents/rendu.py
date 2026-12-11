"""Rendu du devis : HTML (gabarit Jinja, mentions RG_07 codées en dur) puis PDF (WeasyPrint).

Tout ce qui figure sur le document vient du devis figé (`DevisFige` : snapshot_legal, lignes,
ventilation TVA) : aucun montant n'est recalculé ici (RG_03), aucun texte n'est généré.
Les données de l'artisan et du client sont échappées par Jinja (autoescape).

Anti-SSRF : le rendu ne charge aucune ressource externe. Polices et logo sont intégrés en
`data:` ; toute autre URL fait échouer le rendu (`_ChargeurDataSeulement`).
"""

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from typing import Any, Final

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from weasyprint import HTML
from weasyprint.urls import FatalURLFetchingError, URLFetcher, URLFetcherResponse

from app.modules.m5_devis.contrat import DevisFige

_DOSSIER: Final = Path(__file__).parent
_POLICES: Final = _DOSSIER / "polices"
# Espace insécable : l'espace fine (U+202F) de Plus Jakarta Sans est presque invisible
# à l'impression, au risque de lire « 1200 » pour « 1 200 ».
_ESPACE_MILLIERS: Final = "\u00a0"
_ESPACE_INSECABLE: Final = "\u00a0"
_CENTIME: Final = Decimal("0.01")

UNITES: Final = {
    "HEURE": "h",
    "JOUR": "jour",
    "UNITE": "u",
    "FORFAIT": "forfait",
    "LOT": "lot",
    "M": "m",
    "ML": "ml",
    "M2": "m²",
    "M3": "m³",
    "KG": "kg",
}
TYPES_LIGNE: Final = {
    "MAIN_OEUVRE": "Main-d’œuvre",
    "FOURNITURE": "Fourniture",
    "FORFAIT": "Forfait",
}
FORMES_SOCIETE_SANS_CAPITAL: Final = frozenset({"", "EI (dont micro-entreprise)", "EI"})
INDEMNITE_RECOUVREMENT: Final = "40 €"  # art. L441-10 et D441-5 du Code de commerce (B2B)


class RenduImpossible(RuntimeError):
    """Ressource externe demandée pendant le rendu : refusée (anti-SSRF)."""


# ---------------------------------------------------------------------------
# Formats français, sans jamais passer par un flottant (RG_03)
# ---------------------------------------------------------------------------


def _grouper(entier: str) -> str:
    groupes: list[str] = []
    while len(entier) > 3:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    groupes.insert(0, entier)
    return _ESPACE_MILLIERS.join(groupes)


def _decimal(valeur: Any) -> Decimal:
    """Decimal, ou nombre JSON du snapshot relu en texte (jamais via float)."""
    if isinstance(valeur, Decimal):
        return valeur
    if isinstance(valeur, int) and not isinstance(valeur, bool):
        return Decimal(valeur)
    if isinstance(valeur, str):
        return Decimal(valeur)
    raise TypeError(f"Montant attendu en Decimal, entier ou texte : {type(valeur).__name__}")


def euros(valeur: Any) -> str:
    """« 1 200,00 € » (arrondi au centime, ROUND_HALF_UP)."""
    montant = _decimal(valeur).quantize(_CENTIME, rounding=ROUND_HALF_UP)
    signe = "−" if montant < 0 else ""
    entier, _, centimes = f"{abs(montant):f}".partition(".")
    return f"{signe}{_grouper(entier)},{centimes or '00'}{_ESPACE_INSECABLE}€"


def nombre(valeur: Any) -> str:
    """« 2,75 », « 10 », « 1 500 » : sans zéros inutiles."""
    texte = f"{_decimal(valeur):f}"
    entier, _, decimales = texte.partition(".")
    decimales = decimales.rstrip("0")
    signe = "−" if entier.startswith("-") else ""
    entier = entier.lstrip("-")
    return f"{signe}{_grouper(entier)}{',' + decimales if decimales else ''}"


def taux(valeur: Any) -> str:
    return f"{nombre(valeur)}{_ESPACE_INSECABLE}%"


def date_fr(valeur: date | str | None) -> str:
    if valeur is None:
        return ""
    jour = date.fromisoformat(valeur) if isinstance(valeur, str) else valeur
    return jour.strftime("%d/%m/%Y")


def unite(code: str) -> str:
    return UNITES.get(code, code)


def type_ligne(code: str) -> str:
    return TYPES_LIGNE.get(code, code)


def initiales(nom: str | None) -> str:
    """Pastille de l'en-tête sans logo (maquette E12 : « SL » pour Studio Lemoine)."""
    mots = [m for m in (nom or "").replace("-", " ").split() if m[:1].isalnum()]
    return "".join(m[0] for m in mots[:2]).upper()


# ---------------------------------------------------------------------------
# Gabarit
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LogoIntegre:
    contenu: bytes
    type_mime: str

    @property
    def data_uri(self) -> str:
        return f"data:{self.type_mime};base64,{base64.b64encode(self.contenu).decode()}"


@cache
def _environnement() -> Environment:
    env = Environment(
        loader=FileSystemLoader(_DOSSIER / "gabarits"),
        autoescape=select_autoescape(["html"]),
        undefined=StrictUndefined,  # une variable oubliée fait échouer, jamais un trou muet
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update(
        euros=euros, nombre=nombre, taux=taux, date_fr=date_fr, unite=unite, type_ligne=type_ligne
    )
    return env


@cache
def _polices_css() -> str:
    """@font-face de Plus Jakarta Sans (OFL), intégrés en data: (aucun accès disque au rendu)."""
    plages = {
        "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,"
        "U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
        "latin-ext": "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1E00-1E9F,"
        "U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF",
    }
    blocs = []
    for graisse in (500, 700, 800):
        for jeu, plage in plages.items():
            fichier = _POLICES / f"plus-jakarta-sans-{jeu}-{graisse}-normal.woff"
            donnees = base64.b64encode(fichier.read_bytes()).decode()
            blocs.append(
                "@font-face{font-family:'Plus Jakarta Sans';font-style:normal;"
                f"font-weight:{graisse};src:url(data:font/woff;base64,{donnees}) format('woff');"
                f"unicode-range:{plage}}}"
            )
    return "\n".join(blocs)


# Clés lues par le gabarit : absentes d'un snapshot plus ancien (avant la migration 0004,
# par exemple), elles valent None au lieu de faire échouer le rendu (StrictUndefined).
_CLES_ENTREPRISE: Final = (
    "nom_commercial", "forme_juridique", "capital_social", "siret", "immatriculation_registre",
    "code_ape", "numero_tva_intracom", "adresse_siege", "email_contact", "telephone_contact",
    "iban_rib", "logo_url", "soumis_decennale", "decennale_assureur",
    "decennale_assureur_adresse", "decennale_numero", "decennale_zone",
    "decennale_date_validite", "regime_tva", "mediateur_consommation",
)  # fmt: skip
_CLES_CLIENT: Final = ("nom_ou_raison_sociale", "type_client", "siret", "adresse_facturation")
_CLES_CHANTIER: Final = ("libelle", "adresse_chantier")


def _complet(valeur: Any, cles: tuple[str, ...]) -> dict[str, Any]:
    source = valeur if isinstance(valeur, Mapping) else {}
    return {cle: source.get(cle) for cle in cles}


def rendre_html(
    devis: DevisFige,
    logo: LogoIntegre | None,
    *,
    signature_certificat: Mapping[str, Any] | None = None,
) -> str:
    """HTML complet et autonome du devis (même source pour le PDF et l'aperçu E12)."""
    snapshot = devis.snapshot
    entreprise = _complet(snapshot.get("entreprise"), _CLES_ENTREPRISE)
    client = _complet(snapshot.get("client"), _CLES_CLIENT)
    chantier = snapshot.get("chantier")
    forme = entreprise.get("forme_juridique") or ""
    return (
        _environnement()
        .get_template("devis.html")
        .render(
            devis=devis,
            entreprise=entreprise,
            client=client,
            chantier=_complet(chantier, _CLES_CHANTIER) if chantier else None,
            particulier=client.get("type_client") == "PARTICULIER",
            franchise=entreprise.get("regime_tva") == "FRANCHISE_BASE",
            avec_capital=forme not in FORMES_SOCIETE_SANS_CAPITAL
            and entreprise.get("capital_social") is not None,
            initiales=initiales(entreprise.get("nom_commercial")),
            logo=logo.data_uri if logo else None,
            indemnite_recouvrement=INDEMNITE_RECOUVREMENT,
            polices=_polices_css(),
            signature_certificat=signature_certificat,
        )
    )


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


# WeasyPrint n'est pas typé (URLFetcher vu comme Any) ; l'API d'extension documentée est
# justement l'héritage de URLFetcher avec une méthode `fetch` compatible.
class _ChargeurDataSeulement(URLFetcher):  # type: ignore[misc]
    """N'accepte que les URL `data:` (polices et logo intégrés) : ni réseau, ni fichier."""

    def fetch(self, url: str, headers: Any = None) -> URLFetcherResponse:
        if not url.startswith("data:"):
            raise FatalURLFetchingError(f"Ressource externe refusée dans un devis : {url[:80]}")
        return super().fetch(url, headers)


def rendre_pdf(html: str) -> bytes:
    """PDF du devis (calcul synchrone : l'appelant le lance via `asyncio.to_thread`)."""
    try:
        # fail_on_errors : toute ressource refusée ou illisible arrête le rendu au lieu
        # d'être ignorée en silence (un logo manquant ne passe pas inaperçu).
        chargeur = _ChargeurDataSeulement(fail_on_errors=True)
        pdf = HTML(string=html, base_url=None, url_fetcher=chargeur).write_pdf()
    except FatalURLFetchingError as exc:
        raise RenduImpossible(str(exc)) from exc
    if not isinstance(pdf, bytes):  # write_pdf() sans cible rend des octets
        raise RenduImpossible("WeasyPrint n'a pas produit de PDF")
    return pdf
