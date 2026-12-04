"""Simulateur déterministe (développement et tests) : sans réseau ni clé, local par nature.

Refusé en production (registre). Ne renvoie jamais de prix (RG_02).
"""

import re
import unicodedata
from collections.abc import Sequence

from app.modules.m2_ia.fournisseurs.base import FournisseurIndisponible
from app.modules.m3_catalogue.contrat import EntreeCatalogue

TRANSCRIPTION_SIMULEE = "3 prises électriques, 2 heures de main-d'œuvre et 12,5 m2 de peinture."
# Écrire cette phrase dans une saisie simule une panne du fournisseur (bouton « Réessayer »).
PHRASE_PANNE_SIMULEE = "simuler une panne"


class SimulateurTranscription:
    """Rend toujours la même transcription : aucun audio ne quitte le serveur."""

    async def transcrire(self, audio: bytes, type_mime: str, vocabulaire: str = "") -> str:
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
