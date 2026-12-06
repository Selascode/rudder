"""Normalisation des photos de chantier / dossier client (US-35), avant tout stockage S3.

Même hygiène que `m1_auth/logo.py` : reconnaissance au contenu (PNG ou JPEG uniquement),
plafond de pixels (bombe de décompression), redressement EXIF, réduction à 1600 px de côté
et réencodage propre sans métadonnées EXIF (GPS supprimé) ni blocs annexes.
"""

import io
import logging
from dataclasses import dataclass
from typing import Final

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

TAILLE_MAX_OCTETS: Final = 5 * 1024 * 1024  # 5 Mo max pour une photo de chantier
COTE_MAX_PX: Final = 1600
PIXELS_MAX: Final = 25_000_000
QUALITE_JPEG: Final = 85

_SIGNATURE_PNG: Final = b"\x89PNG\r\n\x1a\n"
_SIGNATURE_JPEG: Final = b"\xff\xd8\xff"
_MODES_PNG: Final = frozenset({"1", "L", "LA", "P", "RGB", "RGBA"})
_MODES_JPEG: Final = frozenset({"L", "RGB"})
_TROP_GRANDE: Final = "Image trop grande : 25 millions de pixels maximum."


class PhotoTropLourde(ValueError):
    """Fichier au-delà de 5 Mo."""


class PhotoFormatRefuse(ValueError):
    """Ni PNG ni JPEG d'après sa signature."""


class PhotoIllisible(ValueError):
    """Image corrompue, tronquée ou trop grande une fois décodée."""


@dataclass(frozen=True, slots=True)
class PhotoNormalisee:
    contenu: bytes
    extension: str  # "png" ou "jpg"
    type_mime: str


def _format_reconnu(contenu: bytes) -> str | None:
    if contenu.startswith(_SIGNATURE_PNG):
        return "PNG"
    if contenu.startswith(_SIGNATURE_JPEG):
        return "JPEG"
    return None


def normaliser_photo(contenu: bytes) -> PhotoNormalisee:
    if len(contenu) > TAILLE_MAX_OCTETS:
        raise PhotoTropLourde("Photo trop lourde : 5 Mo maximum.")
    fmt = _format_reconnu(contenu)
    if fmt is None:
        raise PhotoFormatRefuse("Format non pris en charge : PNG ou JPG uniquement.")
    try:
        return _reencoder(contenu, fmt)
    except PhotoIllisible:
        raise
    except Image.DecompressionBombError:
        raise PhotoIllisible(_TROP_GRANDE) from None
    except Exception as exc:
        logger.info("Photo refusée : décodage impossible (%s)", type(exc).__name__)
        raise PhotoIllisible(
            "Image illisible : enregistrez-la de nouveau en PNG ou JPG."
        ) from None


def _reencoder(contenu: bytes, fmt: str) -> PhotoNormalisee:
    with Image.open(io.BytesIO(contenu), formats=[fmt]) as source:
        largeur, hauteur = source.size
        if largeur * hauteur > PIXELS_MAX:
            raise PhotoIllisible(_TROP_GRANDE)
        if fmt == "JPEG":
            source.draft("RGB", (COTE_MAX_PX, COTE_MAX_PX))
        image = ImageOps.exif_transpose(source)
    modes = _MODES_PNG if fmt == "PNG" else _MODES_JPEG
    if image.mode not in modes:
        image = image.convert("RGBA" if fmt == "PNG" else "RGB")
    image.thumbnail((COTE_MAX_PX, COTE_MAX_PX), Image.Resampling.LANCZOS)

    transparence = image.info.get("transparency")
    image.info = {} if transparence is None else {"transparency": transparence}

    sortie = io.BytesIO()
    if fmt == "PNG":
        image.save(sortie, "PNG", optimize=True)
        return PhotoNormalisee(sortie.getvalue(), "png", "image/png")
    image.save(sortie, "JPEG", quality=QUALITE_JPEG, optimize=True)
    return PhotoNormalisee(sortie.getvalue(), "jpg", "image/jpeg")
