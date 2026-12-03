"""Reconnaissance des fichiers audio déposés (US-08).

Le format est lu dans les premiers octets, jamais dans le nom ni dans le type annoncé par le
navigateur : seul un audio reconnu est stocké. Formats produits par `MediaRecorder` (WebM
Chrome/Android, MP4 Safari/iOS, Ogg Firefox), plus MP3 et WAV.
"""

from dataclasses import dataclass

TAILLE_MAX_OCTETS = 20 * 1024 * 1024  # ~20 min d'Opus à débit vocal
DUREE_MAX_SECONDES = 15 * 60


@dataclass(frozen=True, slots=True)
class FormatAudio:
    type_mime: str
    extension: str


WEBM = FormatAudio("audio/webm", "webm")
OGG = FormatAudio("audio/ogg", "ogg")
MP4 = FormatAudio("audio/mp4", "m4a")
MP3 = FormatAudio("audio/mpeg", "mp3")
WAV = FormatAudio("audio/wav", "wav")

PAR_EXTENSION = {f.extension: f for f in (WEBM, OGG, MP4, MP3, WAV)}


def reconnaitre(contenu: bytes) -> FormatAudio | None:
    """Format reconnu à sa signature, sinon None."""
    if contenu.startswith(b"\x1a\x45\xdf\xa3"):  # EBML (Matroska / WebM)
        return WEBM
    if contenu.startswith(b"OggS"):
        return OGG
    if contenu[4:8] == b"ftyp":  # ISO BMFF (MP4 / M4A)
        return MP4
    if contenu.startswith(b"ID3") or (
        len(contenu) > 1 and contenu[0] == 0xFF and contenu[1] & 0xE0 == 0xE0
    ):  # MP3 : étiquette ID3 ou trame MPEG
        return MP3
    if contenu.startswith(b"RIFF") and contenu[8:12] == b"WAVE":
        return WAV
    return None


def format_de_la_cle(cle: str) -> FormatAudio | None:
    """Format d'un audio stocké, d'après l'extension posée au dépôt."""
    return PAR_EXTENSION.get(cle.rsplit(".", 1)[-1])
