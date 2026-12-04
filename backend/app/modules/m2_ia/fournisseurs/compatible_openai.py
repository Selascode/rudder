"""Adaptateur « compatible OpenAI » : transcription et extraction (DEC-044).

Couvre les serveurs qui exposent l'API d'OpenAI : Scaleway Generative APIs, Mistral, Ollama,
vLLM, llama.cpp server, speaches (faster-whisper)... Sa localisation dépend de l'adresse
appelée : elle est donc déclarée dans la configuration (`AI_*_LOCALISATION`).

Sortie structurée (`AI_LLM_SORTIE`) : schéma JSON strict (défaut), mode JSON simple ou appel
d'outil forcé, selon ce que le fournisseur sait faire. Dans tous les cas, le JSON rendu est
validé ensuite par `schemas.Extraction` (sans champ prix, RG_02).
"""

import json
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.modules.m2_ia.fournisseurs.base import (
    PROMPT_EXTRACTION,
    SCHEMA_EXTRACTION,
    message_artisan,
)
from app.modules.m2_ia.fournisseurs.http import ClientIA, inexploitable, transcrire_multipart
from app.modules.m3_catalogue.contrat import EntreeCatalogue

Sortie = Literal["json_schema", "json_object", "outil"]
SORTIES: tuple[Sortie, ...] = ("json_schema", "json_object", "outil")
OUTIL = "preparer_devis"


class TranscriptionCompatibleOpenAI:
    """`POST {base}/audio/transcriptions` (multipart), réponse `{"text": ...}`."""

    def __init__(self, client: ClientIA, modele: str) -> None:
        self._client = client
        self._modele = modele

    async def transcrire(self, audio: bytes, type_mime: str, vocabulaire: str = "") -> str:
        # Vocabulaire d'amorce non transmis : champ `prompt` à vérifier chez le fournisseur
        # retenu (Scaleway) avant de l'activer en recette (DEC-049).
        champs = {
            "model": self._modele,
            "language": "fr",
            "response_format": "json",
            "temperature": "0",
        }
        return await transcrire_multipart(
            self._client, "/audio/transcriptions", champs, audio, type_mime
        )


# Enveloppe de réponse de `/chat/completions` : seuls les champs lus sont déclarés.
class _Fonction(BaseModel):
    name: str
    arguments: str | dict[str, Any]


class _AppelOutil(BaseModel):
    function: _Fonction


class _Message(BaseModel):
    content: str | None = None
    refusal: str | None = None
    tool_calls: list[_AppelOutil] | None = None


class _Choix(BaseModel):
    message: _Message
    finish_reason: str | None = None


class _Completion(BaseModel):
    choices: list[_Choix] = Field(min_length=1)


class ExtractionCompatibleOpenAI:
    """`POST {base}/chat/completions` ; rend l'objet JSON produit par le modèle."""

    def __init__(self, client: ClientIA, modele: str, sortie: Sortie) -> None:
        self._client = client
        self._modele = modele
        self._sortie = sortie

    def requete(self, texte: str, catalogue: Sequence[EntreeCatalogue]) -> dict[str, Any]:
        requete: dict[str, Any] = {
            "model": self._modele,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": PROMPT_EXTRACTION},
                {"role": "user", "content": message_artisan(texte, catalogue)},
            ],
        }
        if self._sortie == "json_schema":
            requete["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "extraction_devis",
                    "strict": True,
                    "schema": SCHEMA_EXTRACTION,
                },
            }
        elif self._sortie == "json_object":
            requete["response_format"] = {"type": "json_object"}
        else:
            requete["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": OUTIL,
                        "description": "Prépare les lignes du devis dicté, sans aucun prix.",
                        "parameters": SCHEMA_EXTRACTION,
                    },
                }
            ]
            requete["tool_choice"] = {"type": "function", "function": {"name": OUTIL}}
        return requete

    async def extraire(self, texte: str, catalogue: Sequence[EntreeCatalogue]) -> object:
        corps = await self._client.post("/chat/completions", json=self.requete(texte, catalogue))
        try:
            choix = _Completion.model_validate(corps).choices[0]
        except ValidationError:
            raise inexploitable(self._client.nom) from None
        # Réponse tronquée ou refus du modèle : jamais de ligne devinée.
        if choix.finish_reason == "length" or choix.message.refusal:
            raise inexploitable(self._client.nom)
        brut = self._json_rendu(choix.message)
        if not isinstance(brut, dict):
            raise inexploitable(self._client.nom)
        return brut

    def _json_rendu(self, message: _Message) -> object:
        if self._sortie == "outil":
            appels = [a for a in message.tool_calls or () if a.function.name == OUTIL]
            if len(appels) != 1:
                raise inexploitable(self._client.nom)
            arguments = appels[0].function.arguments
            if isinstance(arguments, dict):  # certains serveurs rendent déjà l'objet
                return arguments
            texte = arguments
        elif message.content is None:
            raise inexploitable(self._client.nom)
        else:
            texte = message.content
        try:
            rendu: object = json.loads(texte)
        except ValueError:
            raise inexploitable(self._client.nom) from None
        return rendu
