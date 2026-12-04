"""Transcription locale par le serveur whisper.cpp (`whisper-server`, DEC-044).

Local par nature : l'audio ne quitte pas l'infrastructure de Rudder (profil compose
`ia-local`). Point d'entrée natif `POST {base}/inference` (multipart), réponse
`{"text": ...}`. Le serveur doit être lancé avec `--convert` (ffmpeg) : les navigateurs
enregistrent en WebM, Ogg ou MP4, pas en WAV. Le modèle est choisi au lancement du serveur.
"""

from app.modules.m2_ia.fournisseurs.http import ClientIA, transcrire_multipart


class TranscriptionWhisperCpp:
    def __init__(self, client: ClientIA) -> None:
        self._client = client

    async def transcrire(self, audio: bytes, type_mime: str) -> str:
        champs = {"language": "fr", "response_format": "json", "temperature": "0"}
        return await transcrire_multipart(self._client, "/inference", champs, audio, type_mime)
