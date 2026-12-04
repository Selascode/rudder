"""Client HTTP commun des adaptateurs (DEC-044).

Bornes : chaque tentative dure au plus `delai` secondes (connexion, envoi et lecture compris),
et l'appel fait au plus `tentatives` essais, relancés seulement sur panne réseau, délai
dépassé, 429 ou 5xx, avec une pause doublée à chaque fois. Toute autre erreur est définitive.
Tout échec devient `FournisseurIndisponible` avec un message générique.

Les logs ne portent que le nom de l'adaptateur, la cause (code HTTP, type d'erreur réseau) et
le numéro de tentative : jamais de corps de requête ou de réponse, ni la clé.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from app.modules.m2_ia import audio
from app.modules.m2_ia.fournisseurs.base import (
    MESSAGE_INDISPONIBLE,
    MESSAGE_INEXPLOITABLE,
    FournisseurIndisponible,
)

logger = logging.getLogger(__name__)

TAILLE_MAX_REPONSE = 1_000_000  # octets : une extraction de 200 lignes tient très largement
PAUSE_SECONDES = 1.0  # avant la 2e tentative, puis doublée
PAUSE_MAX_SECONDES = 8.0
# Erreurs passagères : relancées. Les autres (400, 401, 403, 404, 413, 422...) ne le sont pas.
_A_RELANCER = frozenset({408, 425, 429, 500, 502, 503, 504})


def pause_avant(tentative: int) -> float:
    """Pause avant la tentative n (n ≥ 2)."""
    return min(PAUSE_SECONDES * 2.0 ** (tentative - 2), PAUSE_MAX_SECONDES)


def inexploitable(nom: str) -> FournisseurIndisponible:
    """Réponse reçue mais inutilisable : journalisée sans son contenu."""
    logger.warning("IA %s : réponse inexploitable", nom)
    return FournisseurIndisponible(MESSAGE_INEXPLOITABLE)


@dataclass(frozen=True, slots=True)
class ClientIA:
    nom: str  # adaptateur et capacité, ex. « compatible_openai (extraction) »
    base_url: str
    cle: SecretStr | None
    delai: float
    tentatives: int
    # Transport simulé dans les tests (aucun appel réseau réel) ; None : réseau.
    transport: httpx.AsyncBaseTransport | None = None

    async def post(
        self,
        chemin: str,
        *,
        json: object = None,
        data: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> object:
        """Corps JSON de la réponse, ou `FournisseurIndisponible`."""
        for tentative in range(1, self.tentatives + 1):
            if tentative > 1:
                await asyncio.sleep(pause_avant(tentative))
            try:
                async with asyncio.timeout(self.delai):
                    reponse = await self._envoyer(chemin, json=json, data=data, files=files)
            except TimeoutError:
                cause = "délai dépassé"
            except httpx.HTTPError as exc:
                cause = f"réseau ({type(exc).__name__})"
            else:
                if reponse.is_success:
                    return self._corps(reponse)
                if reponse.status_code not in _A_RELANCER:
                    logger.warning("IA %s : refus HTTP %s", self.nom, reponse.status_code)
                    raise FournisseurIndisponible(MESSAGE_INDISPONIBLE)
                cause = f"HTTP {reponse.status_code}"
            logger.warning(
                "IA %s : %s (tentative %s/%s)", self.nom, cause, tentative, self.tentatives
            )
        raise FournisseurIndisponible(MESSAGE_INDISPONIBLE)

    async def _envoyer(self, chemin: str, **requete: Any) -> httpx.Response:
        entetes = {"Authorization": f"Bearer {self.cle.get_secret_value()}"} if self.cle else {}
        async with httpx.AsyncClient(
            base_url=self.base_url,
            transport=self.transport,
            timeout=self.delai,
            follow_redirects=False,
        ) as client:
            return await client.post(chemin, headers=entetes, **requete)

    def _corps(self, reponse: httpx.Response) -> object:
        if len(reponse.content) > TAILLE_MAX_REPONSE:
            raise inexploitable(self.nom)
        try:
            corps: object = reponse.json()
        except ValueError:
            raise inexploitable(self.nom) from None
        return corps


_EXTENSIONS = {f.type_mime: f.extension for f in audio.PAR_EXTENSION.values()}


class _Transcription(BaseModel):
    text: str


async def transcrire_multipart(
    client: ClientIA, chemin: str, champs: dict[str, str], contenu: bytes, type_mime: str
) -> str:
    """Envoi multipart commun aux API de transcription (`file` + champs) ; réponse `{text}`."""
    if not contenu:
        raise FournisseurIndisponible("L'enregistrement est vide.")
    fichier = (f"dictee.{_EXTENSIONS.get(type_mime, 'bin')}", contenu, type_mime)
    corps = await client.post(chemin, data=champs, files={"file": fichier})
    try:
        return _Transcription.model_validate(corps).text
    except ValidationError:
        raise inexploitable(client.nom) from None
