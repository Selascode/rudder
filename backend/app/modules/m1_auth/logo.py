"""Normalisation du logo de l'entreprise (US-04), avant tout stockage.

Le fichier reçu n'est jamais stocké tel quel : il est reconnu à ses premiers octets (PNG ou
JPEG, jamais SVG, qui peut porter du script ou des appels réseau au rendu PDF), décodé par
Pillow avec un plafond de pixels (bombe de décompression), redressé selon son orientation
EXIF, réduit à 1200 px de côté au plus, puis réencodé dans son format d'origine. Le
réencodage ne recopie ni EXIF (GPS compris), ni profil ICC, ni blocs texte, ni données
ajoutées après la fin de l'image.

Fonction pure et synchrone (calcul) : l'appelant la lance via ``asyncio.to_thread``.
"""

import io
import logging
from dataclasses import dataclass
from typing import Final

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

TAILLE_MAX_OCTETS: Final = 2 * 1024 * 1024  # « 2 Mo max » de la maquette E03
COTE_MAX_PX: Final = 1200
# 25 Mpx : au-delà de toute photo de logo raisonnable, et ~100 Mo de mémoire au plus en RGBA.
# Pillow ne refuse d'office qu'au-delà de 179 Mpx : on contrôle avant de décoder.
PIXELS_MAX: Final = 25_000_000
QUALITE_JPEG: Final = 90

_SIGNATURE_PNG: Final = b"\x89PNG\r\n\x1a\n"
_SIGNATURE_JPEG: Final = b"\xff\xd8\xff"
_MODES_PNG: Final = frozenset({"1", "L", "LA", "P", "RGB", "RGBA"})
_MODES_JPEG: Final = frozenset({"L", "RGB"})
_TROP_GRANDE: Final = "Image trop grande : 25 millions de pixels maximum."


class LogoTropLourd(ValueError):
    """Fichier au-delà de 2 Mo."""


class LogoFormatRefuse(ValueError):
    """Ni PNG ni JPEG d'après son contenu (le nom et le type annoncé sont ignorés)."""


class LogoIllisible(ValueError):
    """Image corrompue, tronquée ou trop grande une fois décodée."""


@dataclass(frozen=True, slots=True)
class LogoNormalise:
    contenu: bytes
    extension: str  # "png" ou "jpg"
    type_mime: str


def format_reconnu(contenu: bytes) -> str | None:
    """« PNG », « JPEG » ou None, d'après la signature du fichier."""
    if contenu.startswith(_SIGNATURE_PNG):
        return "PNG"
    if contenu.startswith(_SIGNATURE_JPEG):
        return "JPEG"
    return None


def normaliser_logo(contenu: bytes) -> LogoNormalise:
    if len(contenu) > TAILLE_MAX_OCTETS:
        raise LogoTropLourd("Logo trop lourd : 2 Mo maximum.")
    fmt = format_reconnu(contenu)
    if fmt is None:
        raise LogoFormatRefuse("Format non pris en charge : PNG ou JPG uniquement.")
    try:
        return _reencoder(contenu, fmt)
    except LogoIllisible:
        raise
    except Image.DecompressionBombError:  # au-delà de 179 Mpx, refusé par Pillow dès `open`
        raise LogoIllisible(_TROP_GRANDE) from None
    # Un fichier malformé peut faire lever presque n'importe quoi aux décodeurs (OSError,
    # SyntaxError, struct.error, EOFError, IndexError, DecompressionBombError…) : tout
    # échec de lecture signifie « image illisible » (le plafond de pixels, contrôlé avant le
    # décodage, écarte l'épuisement mémoire).
    except Exception as exc:
        logger.info("Logo refusé : décodage impossible (%s)", type(exc).__name__)
        raise LogoIllisible("Image illisible : enregistrez-la de nouveau en PNG ou JPG.") from None


def _reencoder(contenu: bytes, fmt: str) -> LogoNormalise:
    with Image.open(io.BytesIO(contenu), formats=[fmt]) as source:
        # `open` ne lit que l'en-tête : les dimensions sont connues avant tout décodage.
        largeur, hauteur = source.size
        if largeur * hauteur > PIXELS_MAX:
            raise LogoIllisible(_TROP_GRANDE)
        if fmt == "JPEG":
            # Décodage JPEG directement à l'échelle réduite (1/2, 1/4, 1/8), moins de mémoire.
            source.draft("RGB", (COTE_MAX_PX, COTE_MAX_PX))
        image = ImageOps.exif_transpose(source)  # copie décodée, orientation appliquée
    modes = _MODES_PNG if fmt == "PNG" else _MODES_JPEG
    if image.mode not in modes:
        image = image.convert("RGBA" if fmt == "PNG" else "RGB")
    image.thumbnail((COTE_MAX_PX, COTE_MAX_PX), Image.Resampling.LANCZOS)

    # Seule la transparence (palette ou couleur clé) est une donnée de l'image à garder.
    transparence = image.info.get("transparency")
    image.info = {} if transparence is None else {"transparency": transparence}

    sortie = io.BytesIO()
    if fmt == "PNG":
        image.save(sortie, "PNG", optimize=True)
        return LogoNormalise(sortie.getvalue(), "png", "image/png")
    image.save(sortie, "JPEG", quality=QUALITE_JPEG, optimize=True)
    return LogoNormalise(sortie.getvalue(), "jpg", "image/jpeg")
