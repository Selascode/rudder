"""Registre des adaptateurs d'IA et contrôle de la configuration (DEC-044).

Chaque capacité (transcription, extraction) se choisit séparément : `AI_STT_*`, `AI_LLM_*`.
Chaque adaptateur déclare sa localisation (local, UE, hors UE) : imposée quand elle ne dépend
pas de l'adresse appelée (simulateur, whisper.cpp), sinon déclarée dans la configuration.

`fournisseurs()` contrôle toute la configuration avant le premier appel : au moindre défaut,
`ConfigurationIAInvalide` liste les variables en cause (jamais leur valeur secrète) et le
worker ne démarre pas.
"""

import ipaddress
import logging
import re
from dataclasses import dataclass
from typing import Literal, get_args
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.modules.m2_ia.fournisseurs.base import (
    ConfigurationIAInvalide,
    Extracteur,
    Fournisseurs,
    Localisation,
    Transcripteur,
)
from app.modules.m2_ia.fournisseurs.compatible_openai import (
    SORTIES,
    ExtractionCompatibleOpenAI,
    Sortie,
    TranscriptionCompatibleOpenAI,
)
from app.modules.m2_ia.fournisseurs.http import ClientIA, pause_avant
from app.modules.m2_ia.fournisseurs.simulateur import (
    SimulateurExtraction,
    SimulateurTranscription,
)
from app.modules.m2_ia.fournisseurs.whisper_cpp import TranscriptionWhisperCpp

logger = logging.getLogger(__name__)

Capacite = Literal["STT", "LLM"]
_LIBELLE: dict[Capacite, str] = {"STT": "transcription", "LLM": "extraction"}
TENTATIVES_MAX = 5
DELAI_MAX_SECONDES = 300.0


@dataclass(frozen=True, slots=True)
class Adaptateur:
    # Imposée par l'adaptateur ; None : déclarée par `AI_<capacité>_LOCALISATION`.
    localisation: Localisation | None
    serveur: bool  # appelle un serveur : `AI_<capacité>_BASE_URL` requise
    avec_modele: bool  # `AI_<capacité>_MODEL` requis et transmis ; sinon ignoré


ADAPTATEURS: dict[Capacite, dict[str, Adaptateur]] = {
    "STT": {
        "simulateur": Adaptateur(Localisation.LOCAL, serveur=False, avec_modele=False),
        "compatible_openai": Adaptateur(None, serveur=True, avec_modele=True),
        # Le modèle est choisi au lancement de whisper-server, pas à l'appel.
        "whisper_cpp": Adaptateur(Localisation.LOCAL, serveur=True, avec_modele=False),
    },
    "LLM": {
        "simulateur": Adaptateur(Localisation.LOCAL, serveur=False, avec_modele=False),
        "compatible_openai": Adaptateur(None, serveur=True, avec_modele=True),
    },
}


@dataclass(frozen=True, slots=True)
class Choix:
    """Configuration validée d'une capacité."""

    capacite: Capacite
    fournisseur: str
    localisation: Localisation
    modele: str | None
    base_url: str | None
    cle: SecretStr | None

    def __str__(self) -> str:
        modele = f", modèle {self.modele}" if self.modele else ""
        return f"{_LIBELLE[self.capacite]} {self.fournisseur} ({self.localisation}{modele})"


# Clé d'API : caractères ASCII imprimables, sans espace, guillemets ni chevrons.
_CLE_LISIBLE = re.compile(r"[!#-&(-;=?-~]+")


def hote_local(hote: str) -> bool:
    """Adresse de la machine ou du réseau privé : IP privée ou de bouclage, `localhost`, nom
    de service Docker (sans point) ou nom en `.internal` (ex. `host.docker.internal`)."""
    try:
        ip = ipaddress.ip_address(hote)
    except ValueError:
        return "." not in hote or hote.endswith(".internal")
    return ip.is_private or ip.is_loopback or ip.is_link_local


def _reglage(reglages: Settings, capacite: Capacite, nom: str) -> str | None:
    valeur = getattr(reglages, f"AI_{capacite}_{nom}")
    if not isinstance(valeur, str):
        return None
    return valeur.strip() or None


def _choix(reglages: Settings, capacite: Capacite, erreurs: list[str]) -> Choix | None:
    prefixe = f"AI_{capacite}_"
    fournisseur = _reglage(reglages, capacite, "PROVIDER") or reglages.AI_PROVIDER or "simulateur"
    adaptateur = ADAPTATEURS[capacite].get(fournisseur)
    if adaptateur is None:
        connus = ", ".join(ADAPTATEURS[capacite])
        erreurs.append(f"{prefixe}PROVIDER « {fournisseur} » inconnu ({connus}).")
        return None
    nb_erreurs = len(erreurs)
    if fournisseur == "simulateur" and reglages.APP_ENV == "production":
        erreurs.append(f"Simulateur d'IA interdit en production ({prefixe}PROVIDER).")

    declaree = _reglage(reglages, capacite, "LOCALISATION")
    valeurs = ", ".join(Localisation)
    if declaree is not None and declaree not in set(Localisation):
        erreurs.append(f"{prefixe}LOCALISATION « {declaree} » invalide ({valeurs}).")
        return None
    localisation = adaptateur.localisation
    if localisation is None:
        if declaree is None:
            erreurs.append(f"{prefixe}LOCALISATION requise pour {fournisseur} ({valeurs}).")
            return None
        localisation = Localisation(declaree)
    elif declaree is not None and declaree != localisation:
        erreurs.append(f"{prefixe}LOCALISATION : {fournisseur} est « {localisation} » par nature.")
    if localisation is Localisation.HORS_UE and reglages.APP_ENV != "development":
        erreurs.append(
            f"{prefixe}LOCALISATION=hors_ue refusée hors développement (APP_ENV="
            f"{reglages.APP_ENV}) : transfert hors UE non encadré (DEC-044)."
        )

    modele = _reglage(reglages, capacite, "MODEL") if adaptateur.avec_modele else None
    if adaptateur.avec_modele and modele is None:
        erreurs.append(f"{prefixe}MODEL requis pour {fournisseur}.")

    base_url = _reglage(reglages, capacite, "BASE_URL") if adaptateur.serveur else None
    if adaptateur.serveur:
        erreurs.extend(_controler_adresse(prefixe, base_url, localisation))
    cle: SecretStr | None = getattr(reglages, f"{prefixe}API_KEY")
    if cle is not None and not cle.get_secret_value().strip():
        cle = None
    if cle is not None and not _CLE_LISIBLE.fullmatch(cle.get_secret_value()):
        # Ex. « <ta clé> » recopié de la documentation : sinon, échec opaque à chaque appel
        # (en-tête HTTP non ASCII). La valeur n'est jamais citée.
        erreurs.append(
            f"{prefixe}API_KEY illisible : recopiez la clé du fournisseur telle quelle "
            "(caractères ASCII, sans espace ni « < > »)."
        )
    if adaptateur.serveur and localisation is not Localisation.LOCAL and cle is None:
        erreurs.append(f"{prefixe}API_KEY requise pour un fournisseur « {localisation} ».")
    if capacite == "LLM" and fournisseur == "compatible_openai":
        sortie = reglages.AI_LLM_SORTIE.strip()
        if sortie not in SORTIES:
            erreurs.append(f"AI_LLM_SORTIE « {sortie} » invalide ({', '.join(SORTIES)}).")
    if len(erreurs) > nb_erreurs:
        return None
    return Choix(capacite, fournisseur, localisation, modele, base_url, cle)


def _controler_adresse(prefixe: str, base_url: str | None, localisation: Localisation) -> list[str]:
    """Adresse http(s) sans identifiants ni paramètres ; https hors du réseau local ; une
    localisation « local » doit désigner la machine ou le réseau privé."""
    variable = f"{prefixe}BASE_URL"
    if base_url is None:
        return [f"{variable} requise."]
    try:
        adresse = urlsplit(base_url)
        hote = adresse.hostname
    except ValueError:  # ex. crochets IPv6 mal formés
        hote = None
    if hote is None or adresse.scheme not in ("http", "https"):
        return [f"{variable} doit être une adresse http(s)."]
    if adresse.username or adresse.password or adresse.query or adresse.fragment:
        return [f"{variable} ne doit contenir ni identifiants ni paramètres (clé : API_KEY)."]
    if localisation is Localisation.LOCAL:
        if not hote_local(hote):
            return [f"{variable} désigne un hôte public : incompatible avec « local »."]
    elif adresse.scheme != "https":
        return [f"{variable} doit être en https pour un fournisseur « {localisation} »."]
    return []


def _controler_bornes(reglages: Settings, erreurs: list[str]) -> None:
    """Délais et tentatives bornés, et un traitement complet (transcription puis extraction)
    plus court que le bail du worker : sinon la demande serait reprise en cours de route."""
    delai, tentatives = reglages.AI_TIMEOUT_SECONDS, reglages.AI_MAX_TENTATIVES
    if not 0 < delai <= DELAI_MAX_SECONDES:
        erreurs.append(f"AI_TIMEOUT_SECONDS doit être compris entre 0 et {DELAI_MAX_SECONDES:g}.")
        return
    if not 1 <= tentatives <= TENTATIVES_MAX:
        erreurs.append(f"AI_MAX_TENTATIVES doit être compris entre 1 et {TENTATIVES_MAX}.")
        return
    par_appel = tentatives * delai + sum(pause_avant(n) for n in range(2, tentatives + 1))
    if 2 * par_appel >= reglages.WORKER_BAIL_MINUTES * 60:
        erreurs.append(
            "AI_TIMEOUT_SECONDS × AI_MAX_TENTATIVES : un traitement pourrait dépasser le bail "
            "du worker (WORKER_BAIL_MINUTES)."
        )


def verifier_configuration(reglages: Settings) -> tuple[Choix, Choix]:
    """Choix de transcription et d'extraction, ou `ConfigurationIAInvalide` (tous les défauts)."""
    erreurs: list[str] = []
    if reglages.AI_PROVIDER not in (None, "simulateur"):
        erreurs.append(
            "AI_PROVIDER n'accepte que « simulateur » : pour un vrai fournisseur, utiliser "
            "AI_STT_PROVIDER et AI_LLM_PROVIDER."
        )
    _controler_bornes(reglages, erreurs)
    stt, llm = (_choix(reglages, capacite, erreurs) for capacite in get_args(Capacite))
    if erreurs or stt is None or llm is None:
        raise ConfigurationIAInvalide(
            "Configuration de l'IA invalide :\n" + "\n".join(f"- {e}" for e in erreurs)
        )
    return stt, llm


def _client(
    choix: Choix, reglages: Settings, transport: httpx.AsyncBaseTransport | None
) -> ClientIA:
    if choix.base_url is None:  # exclu par verifier_configuration (adaptateur à serveur)
        raise ConfigurationIAInvalide(f"AI_{choix.capacite}_BASE_URL requise.")
    return ClientIA(
        nom=f"{choix.fournisseur} ({_LIBELLE[choix.capacite]})",
        base_url=choix.base_url,
        cle=choix.cle,
        delai=reglages.AI_TIMEOUT_SECONDS,
        tentatives=reglages.AI_MAX_TENTATIVES,
        transport=transport,
    )


def _modele(choix: Choix) -> str:
    if choix.modele is None:  # exclu par verifier_configuration (modèle requis)
        raise ConfigurationIAInvalide(f"AI_{choix.capacite}_MODEL requis.")
    return choix.modele


def _sortie(valeur: str) -> Sortie:
    propre = valeur.strip()
    for sortie in SORTIES:  # rétrécit `str` en `Sortie` sans cast
        if propre == sortie:
            return sortie
    raise ConfigurationIAInvalide(f"AI_LLM_SORTIE « {propre} » invalide.")


def _transcripteur(
    choix: Choix, reglages: Settings, transport: httpx.AsyncBaseTransport | None
) -> Transcripteur:
    match choix.fournisseur:
        case "simulateur":
            return SimulateurTranscription()
        case "compatible_openai":
            client = _client(choix, reglages, transport)
            return TranscriptionCompatibleOpenAI(client, _modele(choix))
        case "whisper_cpp":
            return TranscriptionWhisperCpp(_client(choix, reglages, transport))
    raise ConfigurationIAInvalide(f"AI_STT_PROVIDER « {choix.fournisseur} » non branché.")


def _extracteur(
    choix: Choix, reglages: Settings, transport: httpx.AsyncBaseTransport | None
) -> Extracteur:
    match choix.fournisseur:
        case "simulateur":
            return SimulateurExtraction()
        case "compatible_openai":
            client = _client(choix, reglages, transport)
            return ExtractionCompatibleOpenAI(
                client, _modele(choix), _sortie(reglages.AI_LLM_SORTIE)
            )
    raise ConfigurationIAInvalide(f"AI_LLM_PROVIDER « {choix.fournisseur} » non branché.")


def fournisseurs(
    reglages: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None
) -> Fournisseurs:
    """Fournisseurs configurés, après contrôle complet de la configuration.
    `transport` : transport HTTP simulé (tests), jamais renseigné en exécution réelle."""
    reglages = reglages or get_settings()
    stt, llm = verifier_configuration(reglages)
    logger.info("Fournisseurs d'IA : %s ; %s", stt, llm)
    return Fournisseurs(
        _transcripteur(stt, reglages, transport), _extracteur(llm, reglages, transport)
    )
