"""Lecture IA de documents administratifs (E04 attestation décennale, E05 RIB).

Conception RGPD et RG_01 :
- Traitement synchrone en mémoire : aucun fichier n'est stocké sur S3 ni en base.
- Aucun contenu de document n'est écrit dans les logs.
- Validation humaine obligatoire (RG_01) : renvoie uniquement des propositions pour
  préremplir le formulaire, ne modifie jamais `entreprise`.

Pipeline hybride (gratuit en local ou compatible OpenAI UE) :
1. Validation au contenu (magic bytes PNG, JPEG ou PDF, 5 Mo max, contrôle Pillow anti-bombe).
2. PDF avec texte natif : lecture directe via `pypdf` ; pour le RIB, extraction déterministe
   + validation IBAN ISO 13616 (mod 97) ; pour l'attestation, structuration par le LLM
   configuré (`AI_LLM_*`) ou extraction heuristique en mode simulateur.
3. Image (JPG/PNG) : modèle vision local gratuit ou UE (`AI_VISION_PROVIDER=compatible_openai`,
   ex. Ollama `qwen2.5vl` ou Scaleway Pixtral) ; simulateur déterministe en dev/tests.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from PIL import Image, ImageOps
from pypdf import PdfReader

from app.core.config import Settings, get_settings
from app.modules.m2_ia.fournisseurs.base import FournisseurIndisponible, Localisation
from app.modules.m2_ia.fournisseurs.http import ClientIA
from app.modules.m3_catalogue.contrat import EntreeCatalogue
from app.modules.m3_catalogue.schemas import TypeLigne, Unite

logger = logging.getLogger(__name__)

TAILLE_MAX_DOCUMENT: Final = 5 * 1024 * 1024  # 5 Mo
COTE_MAX_PX: Final = 1600
PIXELS_MAX: Final = 25_000_000

_SIG_PNG: Final = b"\x89PNG\r\n\x1a\n"
_SIG_JPEG: Final = b"\xff\xd8\xff"
_SIG_PDF: Final = b"%PDF-"

_RE_IBAN = re.compile(r"\b([A-Z]{2}[0-9]{2}(?:[\s-]?[A-Z0-9]{4}){2,7}(?:[\s-]?[A-Z0-9]{1,4})?)\b")
_RE_DATE_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RE_DATE_FR = re.compile(r"\b(\d{2})[/.-](\d{2})[/.-](\d{4})\b")


class DocumentTropLourd(ValueError):
    """Fichier au-delà de 5 Mo."""


class DocumentFormatRefuse(ValueError):
    """Ni PNG, ni JPEG, ni PDF d'après la signature du fichier."""


class DocumentIllisible(ValueError):
    """Image ou PDF corrompu ou trop grand."""


@dataclass(frozen=True, slots=True)
class ResultatAttestation:
    decennale_assureur: str | None = None
    decennale_assureur_adresse: str | None = None
    decennale_numero: str | None = None
    decennale_zone: str | None = None
    decennale_date_validite: str | None = None  # AAAA-MM-JJ
    source: str = "simulateur"  # "ia" | "texte_pdf" | "simulateur"


@dataclass(frozen=True, slots=True)
class ResultatRib:
    iban_rib: str | None = None
    iban_valide: bool = False
    source: str = "simulateur"


def format_document(contenu: bytes) -> str | None:
    if contenu.startswith(_SIG_PNG):
        return "PNG"
    if contenu.startswith(_SIG_JPEG):
        return "JPEG"
    if contenu.startswith(_SIG_PDF):
        return "PDF"
    return None


def verifier_iban_mod97(iban: str) -> bool:
    """Validation déterministe ISO 13616 (mod 97) d'un IBAN."""
    propre = re.sub(r"[\s-]+", "", iban).upper()
    if (
        len(propre) < 15
        or len(propre) > 34
        or not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", propre)
    ):
        return False
    deplace = propre[4:] + propre[:4]
    chiffres = "".join(str(ord(c) - 55) if c.isalpha() else c for c in deplace)
    reste = 0
    for c in chiffres:
        reste = (reste * 10 + int(c)) % 97
    return reste == 1


def normaliser_iban(brut: str | None) -> tuple[str | None, bool]:
    if not brut:
        return None, False
    propre = re.sub(r"[\s-]+", "", brut).upper()
    if not propre:
        return None, False
    return propre[:34], verifier_iban_mod97(propre)


def _normaliser_date_iso(valeur: str | None) -> str | None:
    if not valeur:
        return None
    v = valeur.strip()
    if _RE_DATE_ISO.fullmatch(v):
        try:
            date.fromisoformat(v)
            return v
        except ValueError:
            return None
    m = _RE_DATE_FR.search(v)
    if m:
        jj, mm, aaaa = m.groups()
        cand = f"{aaaa}-{mm}-{jj}"
        try:
            date.fromisoformat(cand)
            return cand
        except ValueError:
            return None
    return None


def _tronquer(valeur: object, max_len: int) -> str | None:
    if not isinstance(valeur, str):
        return None
    propre = " ".join(valeur.split()).strip()
    return propre[:max_len] if propre else None


def _preparer_image(contenu: bytes, fmt: str) -> tuple[bytes, str]:
    try:
        with Image.open(io.BytesIO(contenu), formats=[fmt]) as source:
            w, h = source.size
            if w * h > PIXELS_MAX:
                raise DocumentIllisible("Image trop grande : 25 millions de pixels maximum.")
            image = ImageOps.exif_transpose(source)
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        image.thumbnail((COTE_MAX_PX, COTE_MAX_PX), Image.Resampling.LANCZOS)
        image.info = {}
        out = io.BytesIO()
        image.save(out, "JPEG", quality=88, optimize=True)
        return out.getvalue(), "image/jpeg"
    except DocumentIllisible:
        raise
    except Image.DecompressionBombError:
        raise DocumentIllisible("Image trop grande : 25 millions de pixels maximum.") from None
    except Exception as exc:
        logger.info("Document image refusé : décodage impossible (%s)", type(exc).__name__)
        raise DocumentIllisible("Image illisible : envoyez une photo PNG ou JPG nette.") from None


def _extraire_texte_pdf(contenu: bytes) -> str:
    try:
        lecteur = PdfReader(io.BytesIO(contenu))
        morceaux: list[str] = []
        for page in lecteur.pages[:3]:
            texte = page.extract_text() or ""
            if texte.strip():
                morceaux.append(texte)
        return "\n".join(morceaux).strip()
    except Exception as exc:
        logger.info("Document PDF refusé : lecture impossible (%s)", type(exc).__name__)
        raise DocumentIllisible("PDF illisible ou protégé par mot de passe.") from None


def _valider_document(contenu: bytes) -> tuple[str, bytes | None, str]:
    """Retourne (format, image_jpeg_ou_None, texte_pdf_ou_vide)."""
    if len(contenu) > TAILLE_MAX_DOCUMENT:
        raise DocumentTropLourd("Document trop lourd : 5 Mo maximum.")
    fmt = format_document(contenu)
    if fmt is None:
        raise DocumentFormatRefuse("Format non pris en charge : PNG, JPG ou PDF uniquement.")
    if fmt == "PDF":
        return fmt, None, _extraire_texte_pdf(contenu)
    img, _mime = _preparer_image(contenu, fmt)
    return fmt, img, ""


def _extraire_iban_du_texte(texte: str) -> tuple[str | None, bool]:
    for m in _RE_IBAN.finditer(texte.upper()):
        iban, ok = normaliser_iban(m.group(1))
        if iban and ok:
            return iban, True
    # Deuxième passe : même invalide, si clairement précédé de IBAN.
    m_label = re.search(r"IBAN\s*[:\-]?\s*([A-Z]{2}[0-9A-Z\s-]{13,40})", texte.upper())
    if m_label:
        return normaliser_iban(m_label.group(1))
    return None, False


def _extraire_attestation_du_texte(texte: str) -> ResultatAttestation:
    """Extraction heuristique locale sur texte PDF (sans appel réseau)."""
    assureur: str | None = None
    adresse: str | None = None
    numero: str | None = None
    zone: str | None = None
    validite: str | None = None

    m_ass = re.search(
        r"(?:assureur|compagnie|soci[eé]t[eé]\s+d['’]assurance)\s*[:\-]\s*(.+)", texte, re.I
    )
    if m_ass:
        assureur = _tronquer(m_ass.group(1).splitlines()[0], 255)

    m_adr = re.search(
        r"(?:adresse(?:\s+de\s+l['’]assureur)?|si[eè]ge)\s*[:\-]\s*(.+)", texte, re.I
    )
    if m_adr:
        adresse = _tronquer(m_adr.group(1).splitlines()[0], 500)

    m_num = re.search(
        r"(?:n[°o]\s*(?:de\s*)?(?:contrat|police)|police|contrat)\s*[:\-]?\s*"
        r"([A-Z0-9][A-Z0-9./-]{3,40})",
        texte,
        re.I,
    )
    if m_num:
        numero = _tronquer(m_num.group(1), 100)

    m_zone = re.search(
        r"(?:zone\s+g[eé]ographique|territoire|couverture\s+g[eé]ographique)\s*[:\-]\s*(.+)",
        texte,
        re.I,
    )
    if m_zone:
        zone = _tronquer(m_zone.group(1).splitlines()[0], 255)
    elif re.search(r"france\s+m[eé]tropolitaine", texte, re.I):
        zone = "France métropolitaine"

    m_val = re.search(
        r"(?:jusqu['’]au|valable\s+au|fin\s+de\s+validit[eé]|au)\s*[:\-]?\s*"
        r"(\d{2}[/.-]\d{2}[/.-]\d{4}|\d{4}-\d{2}-\d{2})",
        texte,
        re.I,
    )
    if m_val:
        validite = _normaliser_date_iso(m_val.group(1))
    else:
        dates = _RE_DATE_FR.findall(texte)
        if dates:
            jj, mm, aaaa = dates[-1]
            validite = _normaliser_date_iso(f"{aaaa}-{mm}-{jj}")

    return ResultatAttestation(
        decennale_assureur=assureur,
        decennale_assureur_adresse=adresse,
        decennale_numero=numero,
        decennale_zone=zone,
        decennale_date_validite=validite,
        source="texte_pdf",
    )


def _client_vision_ou_llm(
    settings: Settings, *, besoin_vision: bool
) -> tuple[ClientIA, str] | None:
    """Construit un ClientIA compatible OpenAI (local gratuit Ollama ou UE) si configuré."""
    if besoin_vision:
        fournisseur = (settings.AI_VISION_PROVIDER or "").strip().lower()
        modele = (settings.AI_VISION_MODEL or "").strip()
        base_url = (settings.AI_VISION_BASE_URL or settings.AI_LLM_BASE_URL or "").strip()
        cle = settings.AI_VISION_API_KEY or settings.AI_LLM_API_KEY
        loc_brut = settings.AI_VISION_LOCALISATION or settings.AI_LLM_LOCALISATION or "local"
        loc = loc_brut.strip().lower()
    else:
        fournisseur = (settings.AI_LLM_PROVIDER or "").strip().lower()
        modele = (settings.AI_LLM_MODEL or "").strip()
        base_url = (settings.AI_LLM_BASE_URL or "").strip()
        cle = settings.AI_LLM_API_KEY
        loc = (settings.AI_LLM_LOCALISATION or "local").strip().lower()

    if fournisseur != "compatible_openai" or not modele or not base_url:
        return None
    if loc == Localisation.HORS_UE and settings.APP_ENV != "development":
        raise FournisseurIndisponible("Fournisseur IA hors UE refusé hors développement.")

    client = ClientIA(
        nom="compatible_openai (vision)" if besoin_vision else "compatible_openai (document)",
        base_url=base_url,
        cle=cle,
        delai=min(settings.AI_TIMEOUT_SECONDS, 45.0),
        tentatives=1,
    )
    return client, modele


_PROMPT_ATTESTATION = (
    "Tu lis une attestation d'assurance décennale française pour un artisan du BTP. "
    "Retourne UNIQUEMENT un objet JSON avec ces clés (null si absent ou illisible, "
    "n'invente rien) : "
    '{"decennale_assureur": str|null, "decennale_assureur_adresse": str|null, '
    '"decennale_numero": str|null, "decennale_zone": str|null, '
    '"decennale_date_validite": "AAAA-MM-JJ"|null}.'
)

_PROMPT_RIB = (
    "Tu lis un RIB bancaire. Retourne UNIQUEMENT un objet JSON avec la clé "
    '{"iban_rib": str|null} (IBAN sans espaces, null si absent ou illisible, n\'invente rien).'
)


async def _appeler_ia_json(
    client: ClientIA, modele: str, *, prompt: str, texte: str = "", image_jpeg: bytes | None = None
) -> dict[str, Any]:
    contenu_user: Any
    if image_jpeg is not None:
        b64 = base64.b64encode(image_jpeg).decode("ascii")
        contenu_user = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ]
    else:
        contenu_user = f"{prompt}\n\nDocument :\n{texte[:8000]}"

    corps = {
        "model": modele,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": contenu_user}],
    }
    reponse = await client.post("/chat/completions", json=corps)
    choix = reponse.get("choices") if isinstance(reponse, dict) else None
    if not isinstance(choix, list) or not choix:
        raise FournisseurIndisponible("Réponse IA vide.")
    brut = choix[0].get("message", {}).get("content", "")
    if not isinstance(brut, str) or not brut.strip():
        raise FournisseurIndisponible("Réponse IA vide.")
    donnees = json.loads(brut)
    if not isinstance(donnees, dict):
        raise FournisseurIndisponible("Format JSON inattendu.")
    return donnees


async def analyser_attestation(
    contenu: bytes, settings: Settings | None = None
) -> ResultatAttestation:
    cfg = settings or get_settings()
    fmt, image_jpeg, texte_pdf = await asyncio.to_thread(_valider_document, contenu)

    if fmt == "PDF" and texte_pdf:
        cible = _client_vision_ou_llm(cfg, besoin_vision=False)
        if cible is not None:
            try:
                donnees = await _appeler_ia_json(
                    cible[0], cible[1], prompt=_PROMPT_ATTESTATION, texte=texte_pdf
                )
                return ResultatAttestation(
                    decennale_assureur=_tronquer(donnees.get("decennale_assureur"), 255),
                    decennale_assureur_adresse=_tronquer(
                        donnees.get("decennale_assureur_adresse"), 500
                    ),
                    decennale_numero=_tronquer(donnees.get("decennale_numero"), 100),
                    decennale_zone=_tronquer(donnees.get("decennale_zone"), 255),
                    decennale_date_validite=_normaliser_date_iso(
                        _tronquer(donnees.get("decennale_date_validite"), 32)
                    ),
                    source="ia",
                )
            except Exception as exc:
                logger.info("Repli heuristique PDF attestation (%s)", type(exc).__name__)
        return _extraire_attestation_du_texte(texte_pdf)

    if image_jpeg is not None:
        cible_vision = _client_vision_ou_llm(cfg, besoin_vision=True)
        if cible_vision is not None:
            donnees = await _appeler_ia_json(
                cible_vision[0], cible_vision[1], prompt=_PROMPT_ATTESTATION, image_jpeg=image_jpeg
            )
            return ResultatAttestation(
                decennale_assureur=_tronquer(donnees.get("decennale_assureur"), 255),
                decennale_assureur_adresse=_tronquer(
                    donnees.get("decennale_assureur_adresse"), 500
                ),
                decennale_numero=_tronquer(donnees.get("decennale_numero"), 100),
                decennale_zone=_tronquer(donnees.get("decennale_zone"), 255),
                decennale_date_validite=_normaliser_date_iso(
                    _tronquer(donnees.get("decennale_date_validite"), 32)
                ),
                source="ia",
            )

    # Simulateur déterministe (développement / tests sans modèle vision configuré).
    return ResultatAttestation(
        decennale_assureur="SMABTP",
        decennale_assureur_adresse="8 rue Louis Armand, 75015 Paris",
        decennale_numero="DEC-2026-845120",
        decennale_zone="France métropolitaine",
        decennale_date_validite="2027-12-31",
        source="simulateur",
    )


async def analyser_rib(contenu: bytes, settings: Settings | None = None) -> ResultatRib:
    cfg = settings or get_settings()
    fmt, image_jpeg, texte_pdf = await asyncio.to_thread(_valider_document, contenu)

    if fmt == "PDF" and texte_pdf:
        iban, ok = _extraire_iban_du_texte(texte_pdf)
        if iban:
            return ResultatRib(iban_rib=iban, iban_valide=ok, source="texte_pdf")

    if image_jpeg is not None:
        cible_vision = _client_vision_ou_llm(cfg, besoin_vision=True)
        if cible_vision is not None:
            donnees = await _appeler_ia_json(
                cible_vision[0], cible_vision[1], prompt=_PROMPT_RIB, image_jpeg=image_jpeg
            )
            iban, ok = normaliser_iban(_tronquer(donnees.get("iban_rib"), 50))
            return ResultatRib(iban_rib=iban, iban_valide=ok, source="ia")

    # Simulateur déterministe (IBAN français de test valide au sens mod 97).
    iban_sim, ok_sim = normaliser_iban("FR7630006000011234567890189")
    return ResultatRib(iban_rib=iban_sim, iban_valide=ok_sim, source="simulateur")


@dataclass(frozen=True, slots=True)
class PropositionPrestationPdf:
    """Ligne extraite d'un PDF de tarifs (US-28, RG_01 : à valider par l'artisan)."""

    designation: str
    type_ligne: TypeLigne
    unite: Unite
    prix_unitaire_ht: Decimal | None


@dataclass(frozen=True, slots=True)
class SuggestionOubliIA:
    """Ligne souvent oubliée sur ce chantier (US-21, RG_02 : jamais de prix côté IA)."""

    designation: str
    type_ligne: TypeLigne
    unite: Unite
    raison: str
    reference_catalogue: str | None = None


_UNITES_PDF: dict[str, Unite] = {
    "m2": "M2",
    "m²": "M2",
    "m3": "M3",
    "ml": "ML",
    "m": "M",
    "u": "UNITE",
    "unite": "UNITE",
    "unité": "UNITE",
    "h": "HEURE",
    "heure": "HEURE",
    "j": "JOUR",
    "jour": "JOUR",
    "kg": "KG",
    "lot": "LOT",
    "forfait": "FORFAIT",
    "ft": "FORFAIT",
}

_RE_LIGNE_TARIF = re.compile(
    r"^(?P<desig>[^\d€;\n]{3,160}?)\s*(?:[;:\t]|\s{2,}|\s+)\s*"
    r"(?P<prix>\d{1,6}(?:[.,]\d{1,2})?)\s*€?\s*(?:/\s*(?P<unite>m²|m2|m3|ml|m|h|heure|jour|forfait|ft|lot|kg|unit[eé]|u))?$",
    re.I,
)


def _decimal_positif(brut: object) -> Decimal | None:
    if brut is None or isinstance(brut, bool):
        return None
    texte = str(brut).strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        val = Decimal(texte)
    except InvalidOperation:
        return None
    if val < 0 or val > Decimal("99999999.99"):
        return None
    return val.quantize(Decimal("0.01"))


def _unite_pdf(brut: object) -> Unite:
    if isinstance(brut, str):
        cle = brut.strip().lower()
        if cle in _UNITES_PDF:
            return _UNITES_PDF[cle]
        maj = brut.strip().upper()
        if maj in ("M2", "M3", "ML", "M", "UNITE", "HEURE", "JOUR", "KG", "LOT", "FORFAIT"):
            return maj  # type: ignore[return-value]
    return "UNITE"


def _type_ligne_pdf(brut: object, unite: Unite) -> TypeLigne:
    if isinstance(brut, str):
        maj = brut.strip().upper()
        if maj in ("FOURNITURE", "MAIN_OEUVRE", "FORFAIT"):
            return maj  # type: ignore[return-value]
    if unite in ("HEURE", "JOUR"):
        return "MAIN_OEUVRE"
    return "FORFAIT" if unite == "FORFAIT" else "FOURNITURE"


def _extraire_tarifs_heuristique(texte: str) -> list[PropositionPrestationPdf]:
    resultats: list[PropositionPrestationPdf] = []
    vus: set[str] = set()
    for brut in texte.splitlines():
        ligne = " ".join(brut.split()).strip()
        m = _RE_LIGNE_TARIF.match(ligne)
        if not m:
            continue
        desig = m.group("desig").strip(" -–—:;")[:200]
        if len(desig) < 3 or desig.lower() in vus:
            continue
        vus.add(desig.lower())
        unite = _unite_pdf(m.group("unite"))
        resultats.append(
            PropositionPrestationPdf(
                designation=desig,
                type_ligne=_type_ligne_pdf(None, unite),
                unite=unite,
                prix_unitaire_ht=_decimal_positif(m.group("prix")),
            )
        )
        if len(resultats) >= 100:
            break
    return resultats


_PROMPT_CATALOGUE_PDF = (
    "Tu extrais les prestations et tarifs HT d'un document PDF d'artisan du BTP. "
    "Retourne UNIQUEMENT un objet JSON : "
    '{"prestations": [{"designation": str, '
    '"type_ligne": "FOURNITURE"|"MAIN_OEUVRE"|"FORFAIT", '
    '"unite": "UNITE"|"M2"|"M3"|"ML"|"M"|"HEURE"|"JOUR"|"KG"|"LOT"|"FORFAIT", '
    '"prix_unitaire_ht": "45.50"|null}]}. '
    "N'invente jamais de prix absent (mets null si absent)."
)


async def analyser_catalogue_pdf(
    contenu: bytes, settings: Settings | None = None
) -> list[PropositionPrestationPdf]:
    """US-28 : extrait des propositions de prestations d'un PDF ≤ 5 Mo sans écrire en base."""
    cfg = settings or get_settings()
    if len(contenu) > TAILLE_MAX_DOCUMENT:
        raise DocumentTropLourd("PDF trop lourd : 5 Mo maximum.")
    if format_document(contenu) != "PDF":
        raise DocumentFormatRefuse("Format non pris en charge : fichier PDF uniquement.")

    def _lire_pages() -> str:
        try:
            lecteur = PdfReader(io.BytesIO(contenu))
            morceaux = [(p.extract_text() or "") for p in lecteur.pages[:10]]
            return "\n".join(m for m in morceaux if m.strip()).strip()
        except Exception as exc:
            logger.info("Catalogue PDF refusé : lecture impossible (%s)", type(exc).__name__)
            raise DocumentIllisible("PDF illisible ou protégé par mot de passe.") from None

    texte = await asyncio.to_thread(_lire_pages)
    if not texte:
        return []

    cible = _client_vision_ou_llm(cfg, besoin_vision=False)
    if cible is not None:
        try:
            donnees = await _appeler_ia_json(
                cible[0], cible[1], prompt=_PROMPT_CATALOGUE_PDF, texte=texte
            )
            brutes = donnees.get("prestations")
            if isinstance(brutes, list):
                sorties: list[PropositionPrestationPdf] = []
                for item in brutes[:100]:
                    if not isinstance(item, dict):
                        continue
                    desig = _tronquer(item.get("designation"), 200)
                    if not desig:
                        continue
                    unite = _unite_pdf(item.get("unite"))
                    sorties.append(
                        PropositionPrestationPdf(
                            designation=desig,
                            type_ligne=_type_ligne_pdf(item.get("type_ligne"), unite),
                            unite=unite,
                            prix_unitaire_ht=_decimal_positif(item.get("prix_unitaire_ht")),
                        )
                    )
                if sorties:
                    return sorties
        except Exception as exc:
            logger.info("Repli heuristique catalogue PDF (%s)", type(exc).__name__)

    return _extraire_tarifs_heuristique(texte)


_ItemOubli = tuple[str, TypeLigne, Unite, str]
_REGLES_OUBLIS_BTP: tuple[tuple[tuple[str, ...], tuple[_ItemOubli, ...]], ...] = (
    (
        ("carrelage", "faïence", "faience", "carreau"),
        (
            (
                "Colle et joints pour carrelage",
                "FOURNITURE",
                "FORFAIT",
                "Consommables de pose souvent oubliés",
            ),
            (
                "Ragréage et préparation du support",
                "MAIN_OEUVRE",
                "M2",
                "Préparation du sol avant pose",
            ),
            (
                "Évacuation des gravats et déblais",
                "FORFAIT",
                "FORFAIT",
                "Gestion des déchets de chantier",
            ),
        ),
    ),
    (
        ("peinture", "enduit", "plafond", "mur"),
        (
            (
                "Protection et bâchage des sols et mobiliers",
                "FORFAIT",
                "FORFAIT",
                "Protection préalable du chantier",
            ),
            (
                "Préparation des supports et ponçage",
                "MAIN_OEUVRE",
                "M2",
                "Préparation avant mise en peinture",
            ),
            ("Nettoyage de fin de chantier", "FORFAIT", "FORFAIT", "Remise en état après travaux"),
        ),
    ),
    (
        ("plomberie", "salle de bain", "douche", "vasque", "wc", "chauffe-eau", "robinet"),
        (
            (
                "Petites fournitures et raccords d’étanchéité",
                "FOURNITURE",
                "FORFAIT",
                "Joints, raccords et silicone",
            ),
            (
                "Mise en eau et contrôle d’étanchéité",
                "MAIN_OEUVRE",
                "FORFAIT",
                "Essais avant réception",
            ),
            (
                "Évacuation des anciens équipements",
                "FORFAIT",
                "FORFAIT",
                "Dépose et mise en déchetterie",
            ),
        ),
    ),
    (
        ("électri", "electri", "prise", "tableau", "éclairage", "eclairage", "spot"),
        (
            (
                "Gaines, câbles et petit appareillage",
                "FOURNITURE",
                "FORFAIT",
                "Fournitures de raccordement",
            ),
            (
                "Essais et contrôle de conformité électrique",
                "MAIN_OEUVRE",
                "FORFAIT",
                "Vérification de sécurité",
            ),
        ),
    ),
)

_OUBLIS_GENERIQUES: tuple[_ItemOubli, ...] = (
    ("Protection du chantier et bâchage", "FORFAIT", "FORFAIT", "Protection des zones existantes"),
    (
        "Évacuation des déchets et nettoyage fin de chantier",
        "FORFAIT",
        "FORFAIT",
        "Remise au propre en fin de travaux",
    ),
    ("Déplacement et amenée matériel", "FORFAIT", "FORFAIT", "Frais d’intervention sur site"),
)


def _rapprocher_catalogue(
    designation: str, catalogue: Sequence[EntreeCatalogue]
) -> EntreeCatalogue | None:
    cible = designation.casefold()
    for e in catalogue:
        termes = [e.designation, *e.alias]
        if any(t.casefold() in cible or cible in t.casefold() for t in termes if len(t) >= 4):
            return e
    return None


async def suggerer_oublis_devis(
    *,
    objet: str | None,
    lignes_existantes: Sequence[str],
    catalogue: Sequence[EntreeCatalogue],
    settings: Settings | None = None,
) -> list[SuggestionOubliIA]:
    """US-21 : suggère des postes souvent oubliés sur ce chantier.

    RG_02 inviolable : aucun prix n'est renvoyé par l'IA ; le rapprochement catalogue et
    le prix sont résolus côté m5 via le contrat m3.
    """
    _ = settings
    contexte = " ".join([objet or "", *lignes_existantes]).casefold()
    deja = [lg.casefold() for lg in lignes_existantes]
    candidats: list[_ItemOubli] = []

    for mots_cles, suggestions in _REGLES_OUBLIS_BTP:
        if any(m in contexte for m in mots_cles):
            candidats.extend(suggestions)
    if not candidats:
        candidats.extend(_OUBLIS_GENERIQUES)

    resultats: list[SuggestionOubliIA] = []
    vus: set[str] = set()
    for desig, type_ligne, unite, raison in candidats:
        cle = desig.casefold()
        if cle in vus:
            continue
        mots_significatifs = list(re.findall(r"[a-zà-ÿ]{5,}", cle))
        if mots_significatifs and any(any(m in lg for m in mots_significatifs) for lg in deja):
            continue
        vus.add(cle)
        match = _rapprocher_catalogue(desig, catalogue)
        resultats.append(
            SuggestionOubliIA(
                designation=match.designation if match else desig,
                type_ligne=_type_ligne_pdf(match.type_ligne, unite) if match else type_ligne,
                unite=_unite_pdf(match.unite) if match else unite,
                raison=raison,
                reference_catalogue=match.designation if match else None,
            )
        )
        if len(resultats) >= 4:
            break
    return resultats
