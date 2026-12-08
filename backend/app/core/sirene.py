"""Client officiel gratuit Annuaire des Entreprises (DINUM / données INSEE Sirene).

Endpoint public officiel français : `https://recherche-entreprises.api.gouv.fr/search`
Aucune clé API requise, hébergé en France, timeout court (6 s).
Utilisé par E03 (`GET /entreprise/sirene/{siret}`) et B02 (`GET /admin/sirene/{siret}`).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

SIRENE_API_URL = "https://recherche-entreprises.api.gouv.fr/search"
_RE_SIRET = re.compile(r"^[0-9]{14}$")

# Correspondance des codes nature juridique INSEE les plus courants dans le BTP.
_FORMES_JURIDIQUES: dict[str, str] = {
    "1000": "EI",
    "5499": "SARL",
    "5498": "EURL",
    "5710": "SAS",
    "5720": "SASU",
    "5599": "SA",
    "5308": "SNC",
}


class SireneInvalide(ValueError):
    """SIRET mal formé ou clé de Luhn invalide."""


class SireneIntrouvable(LookupError):
    """SIRET introuvable dans le registre officiel."""


class SireneIndisponible(RuntimeError):
    """Service officiel Annuaire des Entreprises temporairement indisponible."""


@dataclass(frozen=True, slots=True)
class InfoSirene:
    siret: str
    siren: str
    nom_commercial: str
    forme_juridique: str | None
    code_ape: str | None
    adresse_siege: str | None
    actif: bool


def siret_luhn_valide(siret: str) -> bool:
    if not _RE_SIRET.fullmatch(siret):
        return False
    # Cas spécial La Poste (356000000) reconnu par l'INSEE.
    if siret.startswith("356000000"):
        return sum(int(c) for c in siret) % 5 == 0
    total = 0
    for i, ch in enumerate(reversed(siret)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _normaliser_ape(brut: object) -> str | None:
    if not isinstance(brut, str):
        return None
    propre = brut.replace(".", "").strip().upper()
    return propre if re.fullmatch(r"^[0-9]{4}[A-Z]$", propre) else None


async def rechercher_siret(
    siret_brut: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> InfoSirene:
    siret = re.sub(r"\s+", "", siret_brut)
    if not siret_luhn_valide(siret):
        raise SireneInvalide("SIRET invalide : 14 chiffres avec clé de contrôle valide attendus.")

    try:
        async with httpx.AsyncClient(timeout=6.0, transport=transport) as client:
            resp = await client.get(SIRENE_API_URL, params={"q": siret, "per_page": 1})
    except httpx.HTTPError as exc:
        logger.warning("Annuaire des Entreprises injoignable (%s)", type(exc).__name__)
        raise SireneIndisponible(
            "Le registre officiel des entreprises est momentanément indisponible."
        ) from None

    if resp.status_code >= 500 or resp.status_code == 429:
        raise SireneIndisponible(
            "Le registre officiel des entreprises est momentanément indisponible."
        )
    if resp.status_code != 200:
        raise SireneIntrouvable("Entreprise introuvable dans le registre officiel.")

    corps = resp.json()
    resultats = corps.get("results") if isinstance(corps, dict) else None
    if not isinstance(resultats, list) or not resultats:
        raise SireneIntrouvable("Aucune entreprise trouvée pour ce SIRET.")

    ent = resultats[0]
    if not isinstance(ent, dict):
        raise SireneIntrouvable("Aucune entreprise trouvée pour ce SIRET.")

    siege_brut = ent.get("siege")
    siege: dict[str, object] = siege_brut if isinstance(siege_brut, dict) else {}
    siret_trouve = str(siege.get("siret") or "")
    siren_trouve = str(ent.get("siren") or "")
    # Vérifie que le résultat correspond bien au SIREN demandé.
    if siren_trouve and siren_trouve != siret[:9]:
        raise SireneIntrouvable("Aucune entreprise trouvée pour ce SIRET.")

    nom = (
        str(ent.get("nom_complet") or ent.get("nom_raison_sociale") or "").strip()
        or "Entreprise"
    )
    nj = str(ent.get("nature_juridique") or "").strip()
    forme = _FORMES_JURIDIQUES.get(nj)
    ape = _normaliser_ape(siege.get("activite_principale") or ent.get("activite_principale"))
    adresse = str(siege.get("adresse") or "").strip() or None
    etat = str(ent.get("etat_administratif") or "A").upper()

    return InfoSirene(
        siret=siret_trouve if _RE_SIRET.fullmatch(siret_trouve) else siret,
        siren=siren_trouve or siret[:9],
        nom_commercial=nom[:255],
        forme_juridique=forme,
        code_ape=ape,
        adresse_siege=adresse,
        actif=(etat == "A"),
    )
