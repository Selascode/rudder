"""Fournisseurs d'IA du worker : transcription (STT) et extraction structurée (LLM).

Deux interfaces, branchées selon `AI_PROVIDER` :
* `simulateur` (défaut, développement et tests) : déterministe, sans réseau ni clé ;
* le fournisseur réel (Whisper + LLM en UE) sera branché dans une PR dédiée, une fois les
  clés et le DPA obtenus (DEC-039). Il utilisera `PROMPT_EXTRACTION`.

Quel que soit le fournisseur, sa réponse est validée par `Extraction` (aucun champ prix) et
le rapprochement avec le catalogue est refait par le code (RG_02).
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings
from app.modules.m3_catalogue.contrat import EntreeCatalogue


class FournisseurIndisponible(Exception):
    """Échec du fournisseur (réseau, délai, quota, réponse refusée). Message pour l'artisan."""


class Transcripteur(Protocol):
    async def transcrire(self, audio: bytes, type_mime: str) -> str: ...


class Extracteur(Protocol):
    async def extraire(self, texte: str, catalogue: Sequence[EntreeCatalogue]) -> object:
        """JSON brut du modèle, validé ensuite par `schemas.Extraction`."""
        ...


@dataclass(frozen=True, slots=True)
class Fournisseurs:
    transcripteur: Transcripteur
    extracteur: Extracteur


# Consigne système du LLM (fournisseur réel). Le catalogue lui est transmis SANS prix.
PROMPT_EXTRACTION = """\
Tu aides un artisan du BTP à préparer un devis à partir de ce qu'il a dicté ou écrit.
Réponds uniquement par un objet JSON : {"objet": texte ou null, "lignes": [...]}.
Chaque ligne : "designation", "quantite" (texte, ex. "2.5"), "unite" parmi HEURE, JOUR, UNITE,
FORFAIT, LOT, M, ML, M2, M3, KG, "type_ligne" parmi MAIN_OEUVRE, FOURNITURE, FORFAIT,
"reference_catalogue" (la désignation ou l'alias du catalogue, recopié à l'identique, si la
ligne y correspond ; sinon null) et "faible_confiance" (true si tu as un doute).
N'invente JAMAIS de prix, de montant, de remise ni de taux de TVA : ne renvoie aucun prix,
même si l'artisan en cite un. Les prix viennent exclusivement du catalogue de l'artisan.
N'ajoute aucune prestation qui n'a pas été demandée.
"""


def fournisseurs() -> Fournisseurs:
    """Fournisseurs configurés (`AI_PROVIDER`). Le simulateur est refusé en production."""
    reglages = get_settings()
    if reglages.AI_PROVIDER == "simulateur":
        if reglages.APP_ENV == "production":
            raise RuntimeError("Simulateur d'IA interdit en production (AI_PROVIDER).")
        return Fournisseurs(SimulateurTranscription(), SimulateurExtraction())
    raise RuntimeError(f"Fournisseur d'IA « {reglages.AI_PROVIDER} » non branché (DEC-039).")


# ---------------------------------------------------------------------------
# Simulateur déterministe
# ---------------------------------------------------------------------------

TRANSCRIPTION_SIMULEE = "3 prises électriques, 2 heures de main-d'œuvre et 12,5 m2 de peinture."
# Écrire cette phrase dans une saisie simule une panne du fournisseur (bouton « Réessayer »).
PHRASE_PANNE_SIMULEE = "simuler une panne"


class SimulateurTranscription:
    """Rend toujours la même transcription : aucun audio ne quitte le serveur."""

    async def transcrire(self, audio: bytes, type_mime: str) -> str:
        if not audio:
            raise FournisseurIndisponible("L'enregistrement est vide.")
        return TRANSCRIPTION_SIMULEE


_SEPARATEURS = re.compile(r"\s*(?:[;\n]|,\s|\.\s|\.$|\bet\b|\bpuis\b)\s*", re.IGNORECASE)
_LIGNE = re.compile(
    r"^(?:(?P<quantite>\d{1,8}(?:[.,]\d{1,2})?)\s*"
    r"(?P<unite>m²|m2|m3|ml|kg|heures?|h|jours?|forfaits?|lots?|unités?|m)?\b\s*)?"
    r"(?:de\s+|d['’]\s*|des\s+|du\s+)?(?P<designation>.+)$",
    re.IGNORECASE,
)
_UNITES = {
    "m²": "M2", "m2": "M2", "m3": "M3", "ml": "ML", "kg": "KG", "h": "HEURE", "heure": "HEURE",
    "heures": "HEURE", "jour": "JOUR", "jours": "JOUR", "forfait": "FORFAIT",
    "forfaits": "FORFAIT", "lot": "LOT", "lots": "LOT", "unité": "UNITE", "unités": "UNITE",
    "m": "M",
}  # fmt: skip


def _normaliser(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte.replace("’", "'"))
    sans_accent = "".join(c for c in decompose if not unicodedata.combining(c))
    return " ".join(sans_accent.casefold().replace("œ", "oe").replace("æ", "ae").split())


def _type_ligne(unite: str) -> str:
    if unite in ("HEURE", "JOUR"):
        return "MAIN_OEUVRE"
    return "FORFAIT" if unite == "FORFAIT" else "FOURNITURE"


def _reference(segment: str, catalogue: Sequence[EntreeCatalogue]) -> str | None:
    """Terme du catalogue (désignation ou alias) le plus long contenu dans le segment."""
    cible = _normaliser(segment)
    termes = [t for e in catalogue for t in (e.designation, *e.alias) if _normaliser(t) in cible]
    return max(termes, key=len) if termes else None


class SimulateurExtraction:
    """Découpe le texte en segments « [quantité] [unité] [de] désignation ». Ne renvoie
    jamais de prix (RG_02) : comme un vrai modèle, il ne fait que citer le catalogue."""

    async def extraire(self, texte: str, catalogue: Sequence[EntreeCatalogue]) -> object:
        if PHRASE_PANNE_SIMULEE in texte.lower():
            raise FournisseurIndisponible("Panne simulée du fournisseur d'IA.")
        lignes = []
        for segment in filter(None, _SEPARATEURS.split(texte.strip())):
            correspondance = _LIGNE.match(segment)
            if correspondance is None:
                continue
            quantite = correspondance["quantite"]
            unite = _UNITES.get((correspondance["unite"] or "unité").lower(), "UNITE")
            designation = correspondance["designation"].strip()
            lignes.append(
                {
                    "designation": designation[:1].upper() + designation[1:],
                    "reference_catalogue": _reference(segment, catalogue),
                    "quantite": quantite.replace(",", ".") if quantite else "1",
                    "unite": unite,
                    "type_ligne": _type_ligne(unite),
                    "faible_confiance": quantite is None,
                }
            )
        return {"objet": None, "lignes": lignes}
