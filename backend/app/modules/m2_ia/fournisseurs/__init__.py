"""Fournisseurs d'IA du worker : transcription (STT) et extraction structurée (LLM).

Adaptateurs choisis par configuration, capacité par capacité (`registre.py`, DEC-044) :
* `simulateur` (défaut, développement et tests) : déterministe, sans réseau ni clé ;
* `compatible_openai` : API d'OpenAI exposée par Scaleway, Mistral, Ollama, vLLM, llama.cpp,
  speaches... (transcription et extraction) ;
* `whisper_cpp` : transcription locale par whisper-server.

Quel que soit le fournisseur, sa réponse est validée par `Extraction` (aucun champ prix) et
le rapprochement avec le catalogue est refait par le code (RG_02).
"""

from app.modules.m2_ia.fournisseurs.base import (
    PROMPT_EXTRACTION,
    SCHEMA_EXTRACTION,
    ConfigurationIAInvalide,
    Extracteur,
    FournisseurIndisponible,
    Fournisseurs,
    Localisation,
    Transcripteur,
    vocabulaire_transcription,
)
from app.modules.m2_ia.fournisseurs.registre import fournisseurs, verifier_configuration
from app.modules.m2_ia.fournisseurs.simulateur import (
    PHRASE_PANNE_SIMULEE,
    TRANSCRIPTION_SIMULEE,
    SimulateurExtraction,
    SimulateurTranscription,
)

__all__ = [
    "PHRASE_PANNE_SIMULEE",
    "PROMPT_EXTRACTION",
    "SCHEMA_EXTRACTION",
    "TRANSCRIPTION_SIMULEE",
    "ConfigurationIAInvalide",
    "Extracteur",
    "FournisseurIndisponible",
    "Fournisseurs",
    "Localisation",
    "SimulateurExtraction",
    "SimulateurTranscription",
    "Transcripteur",
    "fournisseurs",
    "verifier_configuration",
    "vocabulaire_transcription",
]
