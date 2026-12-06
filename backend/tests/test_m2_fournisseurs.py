"""Fournisseurs d'IA modulaires (m2_ia, DEC-044) : registre, adaptateurs et contrat commun.

Aucun appel réseau : les serveurs de modèles sont simulés (`httpx.MockTransport`). Une même
batterie de contrat s'applique à tous les adaptateurs ; RG_02 (aucun prix venu de l'IA) et
l'absence de contenu dans les logs sont vérifiés pour chacun.
"""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, get_args

import httpx
import pytest
from httpx import AsyncClient
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource

from app.core.config import Settings
from app.modules.m2_ia import worker
from app.modules.m2_ia.fournisseurs import (
    PHRASE_PANNE_SIMULEE,
    PROMPT_EXTRACTION,
    SCHEMA_EXTRACTION,
    ConfigurationIAInvalide,
    FournisseurIndisponible,
    Fournisseurs,
    SimulateurExtraction,
    SimulateurTranscription,
    fournisseurs,
    http,
    registre,
)
from app.modules.m2_ia.fournisseurs.base import (
    MESSAGE_INDISPONIBLE,
    MESSAGE_INEXPLOITABLE,
    VOCABULAIRE_MAX_CARACTERES,
    vocabulaire_transcription,
)
from app.modules.m2_ia.fournisseurs.compatible_openai import (
    ExtractionCompatibleOpenAI,
    TranscriptionCompatibleOpenAI,
)
from app.modules.m2_ia.fournisseurs.whisper_cpp import TranscriptionWhisperCpp
from app.modules.m2_ia.schemas import Extraction, LigneExtraite
from app.modules.m3_catalogue.contrat import EntreeCatalogue
from app.modules.m3_catalogue.schemas import TypeLigne, Unite
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte
from tests.test_m2_ia import WEBM, _compte_ia, _demande, _ecrit, _traiter, _vocal
from tests.test_m5_devis import _ok, _prestation

# Marqueur de contenu (texte dicté, réponse du modèle) et clé : jamais dans un log ni un message.
SECRET = "CONFIDENTIEL-7f3a"
CLE = "cle-api-secrete-0d9e"
TEXTE = f"Pose de 3 prises électriques chez M. {SECRET}"
CATALOGUE = (EntreeCatalogue("Prise électrique", "FOURNITURE", "UNITE", ("prise",)),)
URL_UE = "https://ia.exemple.eu/v1"
MESSAGES_PERMIS = {
    MESSAGE_INDISPONIBLE,
    MESSAGE_INEXPLOITABLE,
    "L'enregistrement est vide.",
    "Panne simulée du fournisseur d'IA.",
}

# Réponse d'un modèle qui cite des prix malgré la consigne : ignorés (RG_02).
REPONSE_MODELE: dict[str, Any] = {
    "objet": "Cuisine",
    "prix_total": "999.00",
    "lignes": [
        {
            "designation": f"Prises {SECRET}",
            "reference_catalogue": "prise",
            "quantite": "3",
            "unite": "UNITE",
            "type_ligne": "FOURNITURE",
            "faible_confiance": False,
            "prix_unitaire_ht": "45.00",
        }
    ],
}


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


@pytest.fixture(autouse=True)
def sans_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http, "PAUSE_SECONDES", 0.0)


@pytest.fixture(autouse=True)
def journal_sans_contenu(caplog: pytest.LogCaptureFixture) -> Iterator[None]:
    """Après chaque test : ni contenu, ni réponse du modèle, ni clé dans les logs (RGPD)."""
    caplog.set_level(logging.DEBUG)
    yield
    # `caplog.text` ne garde ici que la phase de nettoyage : relire celle du test lui-même.
    journal = "\n".join(
        f"{r.getMessage()} {r.exc_text or ''}"
        for phase in ("setup", "call")
        for r in caplog.get_records(phase)
    )
    assert SECRET not in journal
    assert CLE not in journal


# ---------------------------------------------------------------------------
# Serveur de modèle simulé
# ---------------------------------------------------------------------------

Reponse = httpx.Response | Exception | Callable[[httpx.Request], Awaitable[httpx.Response]]


@dataclass
class Serveur:
    """Répond selon un script (la dernière réponse se répète) et garde les requêtes reçues."""

    reponses: list[Reponse]
    requetes: list[httpx.Request] = field(default_factory=list)

    async def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.requetes.append(requete)
        reponse = self.reponses.pop(0) if len(self.reponses) > 1 else self.reponses[0]
        return await repondre(reponse, requete)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


async def repondre(reponse: Reponse, requete: httpx.Request) -> httpx.Response:
    """Réponse scriptée ; copie neuve à chaque envoi (une réponse sert plusieurs fois)."""
    if isinstance(reponse, Exception):
        raise reponse
    if isinstance(reponse, httpx.Response):
        return httpx.Response(reponse.status_code, headers=reponse.headers, content=reponse.content)
    return await reponse(requete)


def serveur(*reponses: Reponse) -> Serveur:
    return Serveur(list(reponses))


async def _lent(requete: httpx.Request) -> httpx.Response:
    await asyncio.sleep(5)
    return httpx.Response(200, json={})


def completion(
    objet: object, sortie: str = "json_schema", fin: str = "stop", **message: object
) -> httpx.Response:
    texte = json.dumps(objet, ensure_ascii=False)
    if sortie == "outil":
        appel = {
            "id": "1",
            "type": "function",
            "function": {"name": "preparer_devis", "arguments": texte},
        }
        contenu: dict[str, object] = {"role": "assistant", "content": None, "tool_calls": [appel]}
    else:
        contenu = {"role": "assistant", "content": texte}
    choix = {"index": 0, "message": {**contenu, **message}, "finish_reason": fin}
    return httpx.Response(200, json={"choices": [choix]})


class ReglagesIsoles(Settings):
    """Réglages lus des seuls arguments : ni variables d'environnement, ni .env local."""

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def reglages(**valeurs: object) -> Settings:
    return ReglagesIsoles.model_validate({"APP_ENV": "development", **valeurs})


# ---------------------------------------------------------------------------
# Bancs : un par adaptateur branché sur un serveur
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Banc:
    nom: str
    capacite: Literal["STT", "LLM"]
    valeurs: dict[str, object]
    chemin: str
    sortie: str = "json_schema"
    cle: bool = True

    def construire(self, s: Serveur | None = None, **plus: object) -> Fournisseurs:
        return fournisseurs(reglages(**self.valeurs, **plus), transport=s.transport if s else None)

    def ok(self) -> httpx.Response:
        if self.capacite == "STT":
            return httpx.Response(200, json={"text": f"3 prises {SECRET}"})
        return completion(REPONSE_MODELE, self.sortie)

    async def appeler(self, f: Fournisseurs) -> object:
        if self.capacite == "STT":
            return await f.transcripteur.transcrire(WEBM, "audio/webm")
        return await f.extracteur.extraire(TEXTE, CATALOGUE)


def _stt_ue(**plus: object) -> dict[str, object]:
    return {
        "AI_STT_PROVIDER": "compatible_openai",
        "AI_STT_BASE_URL": URL_UE,
        "AI_STT_MODEL": "whisper-large-v3",
        "AI_STT_LOCALISATION": "ue",
        "AI_STT_API_KEY": CLE,
        **plus,
    }


def _llm_ue(**plus: object) -> dict[str, object]:
    return {
        "AI_LLM_PROVIDER": "compatible_openai",
        "AI_LLM_BASE_URL": URL_UE,
        "AI_LLM_MODEL": "mistral-small",
        "AI_LLM_LOCALISATION": "ue",
        "AI_LLM_API_KEY": CLE,
        **plus,
    }


BANCS_STT = [
    Banc("stt-compatible_openai", "STT", _stt_ue(), "/v1/audio/transcriptions"),
    Banc(
        "stt-whisper_cpp",
        "STT",
        {"AI_STT_PROVIDER": "whisper_cpp", "AI_STT_BASE_URL": "http://whisper:8080"},
        "/inference",
        cle=False,
    ),
]
BANCS_LLM = [
    Banc(f"llm-{sortie}", "LLM", _llm_ue(AI_LLM_SORTIE=sortie), "/v1/chat/completions", sortie)
    for sortie in ("json_schema", "json_object", "outil")
]
BANCS = BANCS_STT + BANCS_LLM
_ids = [b.nom for b in BANCS]


# ---------------------------------------------------------------------------
# Contrat commun à TOUS les adaptateurs (simulateur compris)
# ---------------------------------------------------------------------------

NOMS_EXTRACTEURS = ["simulateur", *(b.nom for b in BANCS_LLM)]


def _extracteur(nom: str) -> tuple[Fournisseurs, Serveur | None]:
    if nom == "simulateur":
        return fournisseurs(reglages()), None
    banc = next(b for b in BANCS_LLM if b.nom == nom)
    s = serveur(banc.ok())
    return banc.construire(s), s


@pytest.mark.parametrize("nom", NOMS_EXTRACTEURS)
async def test_contrat_extraction_validee_sans_prix(nom: str) -> None:
    f, s = _extracteur(nom)
    extraction = Extraction.model_validate(await f.extracteur.extraire(TEXTE, CATALOGUE))
    assert extraction.lignes, nom
    assert "prix" not in extraction.model_dump_json()  # RG_02 : rien du modèle n'en porte
    if s is not None:
        [ligne] = extraction.lignes
        assert (ligne.reference_catalogue, ligne.quantite) == ("prise", Decimal(3))
        assert not hasattr(ligne, "prix_unitaire_ht")


@pytest.mark.parametrize("nom", NOMS_EXTRACTEURS)
async def test_contrat_extraction_panne_message_generique(nom: str) -> None:
    if nom == "simulateur":
        f, texte = fournisseurs(reglages()), f"{TEXTE}, {PHRASE_PANNE_SIMULEE}"
    else:
        banc = next(b for b in BANCS_LLM if b.nom == nom)
        f, texte = banc.construire(serveur(httpx.Response(503, text=SECRET))), TEXTE
    with pytest.raises(FournisseurIndisponible) as erreur:
        await f.extracteur.extraire(texte, CATALOGUE)
    assert str(erreur.value) in MESSAGES_PERMIS and SECRET not in str(erreur.value)


@pytest.mark.parametrize(
    "valeurs",
    [{}, _stt_ue(), {"AI_STT_PROVIDER": "whisper_cpp", "AI_STT_BASE_URL": "http://whisper:8080"}],
    ids=["simulateur", "compatible_openai", "whisper_cpp"],
)
async def test_contrat_transcription(valeurs: dict[str, object]) -> None:
    s = serveur(httpx.Response(200, json={"text": "3 prises"}))
    f = fournisseurs(reglages(**valeurs), transport=s.transport)
    assert isinstance(await f.transcripteur.transcrire(WEBM, "audio/webm"), str)
    # Enregistrement vide : refusé sans appel au fournisseur.
    with pytest.raises(FournisseurIndisponible, match="L'enregistrement est vide."):
        await f.transcripteur.transcrire(b"", "audio/webm")
    assert len(s.requetes) == (1 if valeurs else 0)


# ---------------------------------------------------------------------------
# Contrat HTTP (adaptateurs branchés sur un serveur)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("banc", BANCS, ids=_ids)
async def test_appel_nominal(banc: Banc) -> None:
    s = serveur(banc.ok())
    assert await banc.appeler(banc.construire(s))
    [requete] = s.requetes
    assert (requete.method, requete.url.path) == ("POST", banc.chemin)
    autorisation = requete.headers.get("Authorization")
    assert autorisation == (f"Bearer {CLE}" if banc.cle else None)


PASSAGERES: list[Reponse] = [
    httpx.Response(429, text=SECRET),
    httpx.Response(500, text=SECRET),
    httpx.Response(502),
    httpx.Response(503),
    httpx.Response(504),
    httpx.ConnectError("refusée"),
    httpx.ReadError("coupée"),
    httpx.ReadTimeout("lent"),
]


@pytest.mark.parametrize(
    "panne", PASSAGERES, ids=lambda p: str(getattr(p, "status_code", type(p).__name__))
)
@pytest.mark.parametrize("banc", BANCS, ids=_ids)
async def test_panne_passagere_relancee_puis_erreur(banc: Banc, panne: Reponse) -> None:
    s = serveur(panne)
    with pytest.raises(FournisseurIndisponible) as erreur:
        await banc.appeler(banc.construire(s, AI_MAX_TENTATIVES=3))
    assert str(erreur.value) == MESSAGE_INDISPONIBLE
    assert len(s.requetes) == 3  # borné : jamais plus que AI_MAX_TENTATIVES


@pytest.mark.parametrize("banc", BANCS, ids=_ids)
async def test_panne_passagere_puis_reponse(banc: Banc) -> None:
    s = serveur(httpx.Response(503), banc.ok())
    assert await banc.appeler(banc.construire(s))
    assert len(s.requetes) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404, 413, 422])
@pytest.mark.parametrize("banc", BANCS, ids=_ids)
async def test_refus_definitif_sans_nouvelle_tentative(banc: Banc, code: int) -> None:
    s = serveur(httpx.Response(code, json={"error": f"refus {SECRET}"}))
    with pytest.raises(FournisseurIndisponible, match=MESSAGE_INDISPONIBLE):
        await banc.appeler(banc.construire(s))
    assert len(s.requetes) == 1


@pytest.mark.parametrize("banc", BANCS, ids=_ids)
async def test_chaque_tentative_est_bornee_dans_le_temps(banc: Banc) -> None:
    s = serveur(_lent)
    debut = time.monotonic()
    with pytest.raises(FournisseurIndisponible, match=MESSAGE_INDISPONIBLE):
        await banc.appeler(banc.construire(s, AI_TIMEOUT_SECONDS=0.05, AI_MAX_TENTATIVES=2))
    assert time.monotonic() - debut < 2
    assert len(s.requetes) == 2


@pytest.mark.parametrize(
    "reponse",
    [
        httpx.Response(200, text=f"<html>{SECRET}</html>"),
        httpx.Response(200, json={"inattendu": SECRET}),
        httpx.Response(200, json=[SECRET]),
        httpx.Response(200, content=b'{"text": "' + b"x" * (http.TAILLE_MAX_REPONSE + 1) + b'"}'),
    ],
    ids=["pas-json", "mauvaise-forme", "liste", "trop-grande"],
)
@pytest.mark.parametrize("banc", BANCS, ids=_ids)
async def test_reponse_inexploitable(banc: Banc, reponse: httpx.Response) -> None:
    s = serveur(reponse)
    with pytest.raises(FournisseurIndisponible) as erreur:
        await banc.appeler(banc.construire(s))
    assert str(erreur.value) == MESSAGE_INEXPLOITABLE
    assert len(s.requetes) == 1


# ---------------------------------------------------------------------------
# Transcription : forme des requêtes
# ---------------------------------------------------------------------------


def _champs(requete: httpx.Request) -> str:
    return requete.content.decode("latin-1")


async def test_transcription_compatible_openai_multipart() -> None:
    s = serveur(httpx.Response(200, json={"text": " 3 prises "}))
    f = BANCS_STT[0].construire(s)
    assert isinstance(f.transcripteur, TranscriptionCompatibleOpenAI)
    assert await f.transcripteur.transcrire(WEBM, "audio/webm") == " 3 prises "
    corps = _champs(s.requetes[0])
    for attendu in (
        'name="model"',
        "whisper-large-v3",
        'name="language"',
        'filename="dictee.webm"',
    ):
        assert attendu in corps
    assert s.requetes[0].url == httpx.URL(f"{URL_UE}/audio/transcriptions")


async def test_transcription_whisper_cpp_locale_sans_cle() -> None:
    s = serveur(httpx.Response(200, json={"text": "3 prises"}))
    f = BANCS_STT[1].construire(s)
    assert isinstance(f.transcripteur, TranscriptionWhisperCpp)
    await f.transcripteur.transcrire(WEBM, "audio/mp4")
    [requete] = s.requetes
    assert str(requete.url) == "http://whisper:8080/inference"
    assert "Authorization" not in requete.headers
    assert 'name="model"' not in _champs(requete)
    assert 'name="language"\r\n\r\nfr\r\n' in _champs(requete)
    assert 'filename="dictee.m4a"' in _champs(requete)


async def test_vocabulaire_d_amorce_envoye_a_whisper_cpp_seulement() -> None:
    """DEC-049 : whisper.cpp reçoit les mots du catalogue (champ `prompt`) ; l'adaptateur
    compatible OpenAI ne les transmet pas tant que le fournisseur n'est pas vérifié."""
    vocabulaire = vocabulaire_transcription(CATALOGUE)
    s = serveur(httpx.Response(200, json={"text": "3 prises"}))
    f = BANCS_STT[1].construire(s)
    await f.transcripteur.transcrire(WEBM, "audio/webm", vocabulaire)
    await f.transcripteur.transcrire(WEBM, "audio/webm")
    avec, sans = (_champs(r) for r in s.requetes)
    assert 'name="prompt"' in avec and b"Prise".decode("latin-1") in avec
    assert 'name="prompt"' not in sans
    s = serveur(httpx.Response(200, json={"text": "3 prises"}))
    await BANCS_STT[0].construire(s).transcripteur.transcrire(WEBM, "audio/webm", vocabulaire)
    assert 'name="prompt"' not in _champs(s.requetes[0])


def test_vocabulaire_de_transcription_sans_doublon_et_borne() -> None:
    assert vocabulaire_transcription(()) == ""
    catalogue = (
        EntreeCatalogue("Pose de carrelage sol", "MAIN_OEUVRE", "M2", ("carrelage", "Carrelage")),
        EntreeCatalogue("CARRELAGE", "FOURNITURE", "M2", ()),
    )
    assert vocabulaire_transcription(catalogue) == (
        "Devis de travaux du bâtiment : Pose de carrelage sol, carrelage."
    )
    long = tuple(
        EntreeCatalogue(f"Prestation numéro {i}", "FORFAIT", "FORFAIT", ()) for i in range(200)
    )
    vocabulaire = vocabulaire_transcription(long)
    assert len(vocabulaire) <= VOCABULAIRE_MAX_CARACTERES and vocabulaire.endswith(".")
    assert "Prestation numéro 0," in vocabulaire


def test_schema_et_consigne_demandent_client_et_adresse() -> None:
    for champ in ("client", "type_client", "adresse_chantier", "remarques", "travaux"):
        assert champ in SCHEMA_EXTRACTION["required"] and f'"{champ}"' in PROMPT_EXTRACTION
    # Le modèle écrit les champs dans l'ordre du schéma : travaux listés AVANT les lignes,
    # chaque ligne commence par son numéro de travail (contrôle des oublis, DEC-052).
    champs = list(SCHEMA_EXTRACTION["properties"])
    assert champs.index("travaux") < champs.index("lignes")
    assert next(iter(SCHEMA_EXTRACTION["properties"]["lignes"]["items"]["properties"])) == "travail"
    assert "Aucun élément sans sa ligne" in PROMPT_EXTRACTION and "environ" in PROMPT_EXTRACTION
    assert "N'invente jamais de nom" in PROMPT_EXTRACTION
    assert "faible_confiance" in PROMPT_EXTRACTION and "déformés" in PROMPT_EXTRACTION


# ---------------------------------------------------------------------------
# Extraction : requête, sortie structurée, RG_02
# ---------------------------------------------------------------------------


def _corps(requete: httpx.Request) -> dict[str, Any]:
    corps: dict[str, Any] = json.loads(requete.content)
    return corps


@pytest.mark.parametrize("banc", BANCS_LLM, ids=[b.nom for b in BANCS_LLM])
async def test_extraction_catalogue_envoye_sans_prix(banc: Banc) -> None:
    s = serveur(banc.ok())
    f = banc.construire(s)
    assert isinstance(f.extracteur, ExtractionCompatibleOpenAI)
    await f.extracteur.extraire(TEXTE, CATALOGUE)
    corps = _corps(s.requetes[0])
    assert (corps["model"], corps["temperature"]) == ("mistral-small", 0)
    systeme, artisan = corps["messages"]
    assert systeme == {"role": "system", "content": PROMPT_EXTRACTION}
    donnees = json.loads(artisan["content"])
    assert donnees["texte"] == TEXTE
    assert donnees["catalogue"] == [
        {
            "designation": "Prise électrique",
            "unite": "UNITE",
            "type_ligne": "FOURNITURE",
            "alias": ["prise"],
        }
    ]
    assert "prix" not in artisan["content"]  # RG_02 : le modèle ne voit aucun prix


async def test_extraction_formes_de_sortie() -> None:
    corps = {}
    for banc in BANCS_LLM:
        s = serveur(banc.ok())
        await banc.construire(s).extracteur.extraire(TEXTE, CATALOGUE)
        corps[banc.sortie] = _corps(s.requetes[0])
    schema = corps["json_schema"]["response_format"]
    assert schema["type"] == "json_schema" and schema["json_schema"]["strict"] is True
    assert schema["json_schema"]["schema"] == SCHEMA_EXTRACTION
    assert corps["json_object"]["response_format"] == {"type": "json_object"}
    assert "tools" not in corps["json_object"]
    [outil] = corps["outil"]["tools"]
    assert outil["function"]["parameters"] == SCHEMA_EXTRACTION
    assert corps["outil"]["tool_choice"] == {
        "type": "function",
        "function": {"name": "preparer_devis"},
    }
    assert "response_format" not in corps["outil"]


def test_schema_demande_sans_prix_et_calque_sur_extraction() -> None:
    ligne = SCHEMA_EXTRACTION["properties"]["lignes"]["items"]
    assert set(ligne["properties"]) == set(LigneExtraite.model_fields)
    assert set(ligne["required"]) == set(LigneExtraite.model_fields)
    assert set(SCHEMA_EXTRACTION["properties"]) == set(Extraction.model_fields)
    assert (
        ligne["additionalProperties"] is False
        and SCHEMA_EXTRACTION["additionalProperties"] is False
    )
    assert ligne["properties"]["unite"]["enum"] == [*get_args(Unite), None]
    assert ligne["properties"]["type_ligne"]["enum"] == [*get_args(TypeLigne), None]
    assert "prix" not in json.dumps(SCHEMA_EXTRACTION)
    assert not any("prix" in nom for nom in LigneExtraite.model_fields)


INEXPLOITABLES: list[tuple[str, httpx.Response]] = [
    ("json_schema", completion(REPONSE_MODELE, fin="length")),
    ("json_schema", completion(REPONSE_MODELE, refusal=f"Je refuse {SECRET}")),
    ("json_schema", completion(REPONSE_MODELE, content=None)),
    ("json_object", completion(REPONSE_MODELE, content=f"Voici : {SECRET}")),
    ("json_object", completion([REPONSE_MODELE])),
    ("outil", completion(REPONSE_MODELE, "json_schema")),  # pas d'appel d'outil
    ("outil", completion(REPONSE_MODELE, "outil", tool_calls=[])),
    (
        "outil",
        completion(
            REPONSE_MODELE,
            "outil",
            tool_calls=[{"function": {"name": "autre_outil", "arguments": "{}"}}],
        ),
    ),
    (
        "outil",
        completion(
            REPONSE_MODELE,
            "outil",
            tool_calls=[{"function": {"name": "preparer_devis", "arguments": SECRET}}],
        ),
    ),
    ("json_schema", httpx.Response(200, json={"choices": []})),
]


@pytest.mark.parametrize("sortie,reponse", INEXPLOITABLES)
async def test_reponse_du_modele_inexploitable_jamais_de_ligne_inventee(
    sortie: str, reponse: httpx.Response
) -> None:
    s = serveur(reponse)
    f = fournisseurs(reglages(**_llm_ue(AI_LLM_SORTIE=sortie)), transport=s.transport)
    with pytest.raises(FournisseurIndisponible, match=MESSAGE_INEXPLOITABLE):
        await f.extracteur.extraire(TEXTE, CATALOGUE)


async def test_outil_arguments_deja_decodes() -> None:
    appel = {"function": {"name": "preparer_devis", "arguments": REPONSE_MODELE}}
    s = serveur(completion(REPONSE_MODELE, "outil", tool_calls=[appel]))
    f = fournisseurs(reglages(**_llm_ue(AI_LLM_SORTIE="outil")), transport=s.transport)
    assert await f.extracteur.extraire(TEXTE, CATALOGUE) == REPONSE_MODELE


# ---------------------------------------------------------------------------
# Registre et configuration
# ---------------------------------------------------------------------------


def test_sans_reglage_simulateur_pour_les_deux() -> None:
    for valeurs in ({}, {"AI_PROVIDER": "simulateur"}):
        f = fournisseurs(reglages(**valeurs))
        assert isinstance(f.transcripteur, SimulateurTranscription)
        assert isinstance(f.extracteur, SimulateurExtraction)


def test_capacites_reglees_separement() -> None:
    f = fournisseurs(
        reglages(
            AI_STT_PROVIDER="whisper_cpp",
            AI_STT_BASE_URL="http://whisper:8080",
            **_llm_ue(),
        )
    )
    assert isinstance(f.transcripteur, TranscriptionWhisperCpp)
    assert isinstance(f.extracteur, ExtractionCompatibleOpenAI)
    # AI_PROVIDER=simulateur reste le repli de la capacité non réglée.
    f = fournisseurs(reglages(AI_PROVIDER="simulateur", **_llm_ue()))
    assert isinstance(f.transcripteur, SimulateurTranscription)
    # Espaces en fin de ligne conservés par Docker Compose sur .env : tolérés sur les réglages.
    f = fournisseurs(reglages(**_llm_ue(AI_LLM_MODEL=" modele  ", AI_LLM_SORTIE=" json_schema  ")))
    assert isinstance(f.extracteur, ExtractionCompatibleOpenAI)
    assert f.extracteur.requete("test", ())["model"] == "modele"


def test_hors_ue_accepte_en_developpement_seulement() -> None:
    hors_ue = _llm_ue(AI_LLM_LOCALISATION="hors_ue")
    stt, llm = registre.verifier_configuration(reglages(**hors_ue))
    assert (str(stt.localisation), str(llm.localisation)) == ("local", "hors_ue")
    for env in ("production", "recette", "staging"):
        with pytest.raises(ConfigurationIAInvalide, match="hors_ue refusée hors développement"):
            registre.verifier_configuration(reglages(**hors_ue, APP_ENV=env))


INVALIDES: list[tuple[dict[str, object], str]] = [
    ({"AI_PROVIDER": "scaleway"}, "AI_PROVIDER n'accepte que « simulateur »"),
    ({"AI_STT_PROVIDER": "inconnu"}, "AI_STT_PROVIDER « inconnu » inconnu"),
    ({"AI_LLM_PROVIDER": "whisper_cpp"}, "AI_LLM_PROVIDER « whisper_cpp » inconnu"),
    (_llm_ue(AI_LLM_LOCALISATION=None), "AI_LLM_LOCALISATION requise"),
    (_llm_ue(AI_LLM_LOCALISATION="eu"), "AI_LLM_LOCALISATION « eu » invalide"),
    (_llm_ue(AI_LLM_MODEL=None), "AI_LLM_MODEL requis"),
    (_llm_ue(AI_LLM_BASE_URL=None), "AI_LLM_BASE_URL requise"),
    (_llm_ue(AI_LLM_BASE_URL="ftp://ia.exemple.eu"), "adresse http(s)"),
    (_llm_ue(AI_LLM_BASE_URL="https://[::1/v1"), "adresse http(s)"),
    (_llm_ue(AI_LLM_BASE_URL="https://moi:mdp@ia.exemple.eu/v1"), "ni identifiants"),
    (_llm_ue(AI_LLM_BASE_URL="https://ia.exemple.eu/v1?key=x"), "ni identifiants"),
    (_llm_ue(AI_LLM_BASE_URL="http://ia.exemple.eu/v1"), "doit être en https"),
    (_llm_ue(AI_LLM_API_KEY=None), "AI_LLM_API_KEY requise"),
    (_llm_ue(AI_LLM_API_KEY="  "), "AI_LLM_API_KEY requise"),
    # Exemple de la documentation recopié tel quel : refusé au démarrage, valeur jamais citée.
    (_llm_ue(AI_LLM_API_KEY="<ta clé>"), "AI_LLM_API_KEY illisible"),
    (_llm_ue(AI_LLM_API_KEY="clé-sk-123"), "AI_LLM_API_KEY illisible"),
    (_llm_ue(AI_LLM_API_KEY="sk 123"), "AI_LLM_API_KEY illisible"),
    (_llm_ue(AI_LLM_LOCALISATION="local"), "hôte public : incompatible avec « local »"),
    (_llm_ue(AI_LLM_SORTIE="xml"), "AI_LLM_SORTIE « xml » invalide"),
    (
        {"AI_STT_PROVIDER": "whisper_cpp", "AI_STT_BASE_URL": "https://api.exemple.com"},
        "hôte public",
    ),
    (
        {
            "AI_STT_PROVIDER": "whisper_cpp",
            "AI_STT_BASE_URL": "http://whisper:8080",
            "AI_STT_LOCALISATION": "ue",
        },
        "whisper_cpp est « local » par nature",
    ),
    ({"APP_ENV": "production"}, "Simulateur d'IA interdit en production"),
    ({"AI_TIMEOUT_SECONDS": 0}, "AI_TIMEOUT_SECONDS doit être compris"),
    ({"AI_TIMEOUT_SECONDS": 301}, "AI_TIMEOUT_SECONDS doit être compris"),
    ({"AI_MAX_TENTATIVES": 0}, "AI_MAX_TENTATIVES doit être compris"),
    ({"AI_MAX_TENTATIVES": 6}, "AI_MAX_TENTATIVES doit être compris"),
    ({"AI_TIMEOUT_SECONDS": 300, "AI_MAX_TENTATIVES": 2}, "dépasser le bail du worker"),
]


@pytest.mark.parametrize("valeurs,message", INVALIDES, ids=[m for _, m in INVALIDES])
def test_configuration_invalide_refusee(valeurs: dict[str, object], message: str) -> None:
    valeurs = {k: v for k, v in valeurs.items() if v is not None}
    with pytest.raises(ConfigurationIAInvalide) as erreur:
        fournisseurs(reglages(**valeurs))
    assert message in str(erreur.value)
    assert CLE not in str(erreur.value)


def test_toutes_les_erreurs_d_un_coup_sans_secret() -> None:
    valeurs = _stt_ue(AI_STT_MODEL="", AI_STT_BASE_URL="http://x.exemple.eu")
    valeurs |= _llm_ue(AI_LLM_LOCALISATION="hors_ue", APP_ENV="production")
    with pytest.raises(ConfigurationIAInvalide) as erreur:
        registre.verifier_configuration(reglages(**valeurs))
    message = str(erreur.value)
    for attendu in ("AI_STT_MODEL requis", "AI_STT_BASE_URL doit être en https", "hors_ue refusée"):
        assert attendu in message
    assert CLE not in message


@pytest.mark.parametrize(
    "hote,local",
    [
        ("localhost", True),
        ("127.0.0.1", True),
        ("::1", True),
        ("10.1.2.3", True),
        ("192.168.1.10", True),
        ("ollama", True),
        ("host.docker.internal", True),
        ("api.mistral.ai", False),
        ("8.8.8.8", False),
        ("ollama.exemple.com", False),
    ],
)
def test_hote_local(hote: str, local: bool) -> None:
    assert registre.hote_local(hote) is local


def test_worker_ne_demarre_pas_si_configuration_invalide(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    invalide = reglages(AI_LLM_PROVIDER="compatible_openai", AI_LLM_API_KEY=CLE)
    monkeypatch.setattr(registre, "get_settings", lambda: invalide)
    reclamee = False

    async def reclamer(*_: object, **__: object) -> None:
        nonlocal reclamee
        reclamee = True

    monkeypatch.setattr(worker, "reclamer", reclamer)
    # Fil séparé : `asyncio.run` n'y touche pas à la boucle d'événements des tests.
    with ThreadPoolExecutor(max_workers=1) as fil:
        assert fil.submit(worker.main).result() == 2
    assert not reclamee  # aucune demande réclamée avant le contrôle
    assert "Worker IA non démarré" in caplog.text
    assert "AI_LLM_LOCALISATION requise" in caplog.text


# ---------------------------------------------------------------------------
# Bout en bout : worker + adaptateur compatible OpenAI (base Docker locale)
# ---------------------------------------------------------------------------


def _routeur(transcription: Reponse, extraction: Reponse) -> Serveur:
    async def aiguiller(requete: httpx.Request) -> httpx.Response:
        stt = requete.url.path.endswith("/audio/transcriptions")
        return await repondre(transcription if stt else extraction, requete)

    return serveur(aiguiller)


async def test_worker_avec_un_vrai_adaptateur(client: AsyncClient, compte: Compte) -> None:
    await _prestation(
        client,
        compte,
        designation="Prise électrique",
        type_ligne="FOURNITURE",
        unite="UNITE",
        prix_unitaire_ht="45.50",
    )
    reponse_modele = {
        "objet": "Électricité",
        "lignes": [
            {"designation": "Prises", "reference_catalogue": "Prise électrique", "quantite": "3",
             "unite": "UNITE", "type_ligne": "FOURNITURE", "faible_confiance": False,
             "prix_unitaire_ht": "99.99"},
            {"designation": "Évacuation gravats", "reference_catalogue": None, "quantite": "1",
             "unite": "FORFAIT", "type_ligne": "FORFAIT", "faible_confiance": False, "prix": "300"},
        ],
    }  # fmt: skip
    s = _routeur(
        httpx.Response(200, json={"text": "3 prises électriques"}), completion(reponse_modele)
    )
    f = fournisseurs(reglages(**_stt_ue(), **_llm_ue()), transport=s.transport)

    vocal = (await _vocal(client, compte)).json()
    await _traiter(compte, f)
    suivi = await _demande(client, compte, vocal["id"])
    assert suivi["statut"] == "PRET", suivi["erreur_message"]
    assert suivi["texte"] == "3 prises électriques"
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    lignes = {lg["designation"]: lg for lg in devis["lignes"]}
    # RG_02 : prix du catalogue (rapprochement refait par m3), jamais celui du modèle.
    assert Decimal(lignes["Prise électrique"]["prix_unitaire_ht"]) == Decimal("45.50")
    assert lignes["Évacuation gravats"]["prix_unitaire_ht"] is None
    assert lignes["Évacuation gravats"]["prix_a_renseigner"]
    assert devis["statut"] == "A_VALIDER"  # RG_01 : l'artisan valide
    chemins = [r.url.path for r in s.requetes]
    assert chemins == ["/v1/audio/transcriptions", "/v1/chat/completions"]


async def test_worker_panne_du_fournisseur_puis_reessayer(
    client: AsyncClient, compte: Compte
) -> None:
    en_panne = _routeur(httpx.Response(200, json={"text": "x"}), httpx.ConnectError("refusée"))
    f = fournisseurs(reglages(**_llm_ue()), transport=en_panne.transport)
    demande = (await _ecrit(client, compte, TEXTE)).json()
    await _traiter(compte, f)
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "ERREUR" and suivi["devis_id"] is None
    assert suivi["erreur_message"] == MESSAGE_INDISPONIBLE  # générique, sans contenu
    assert len(en_panne.requetes) == 3

    await _ok(await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth))
    retabli = _routeur(httpx.Response(200, json={"text": "x"}), completion(REPONSE_MODELE))
    await _traiter(compte, fournisseurs(reglages(**_llm_ue()), transport=retabli.transport))
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "PRET" and suivi["devis_id"]


def test_modele_ignore_par_un_adaptateur_sans_modele() -> None:
    """whisper.cpp choisit son modèle au lancement : un AI_STT_MODEL resté dans le .env n'est
    ni exigé ni annoncé au démarrage."""
    stt, _ = registre.verifier_configuration(
        reglages(
            AI_STT_PROVIDER="whisper_cpp",
            AI_STT_BASE_URL="http://whisper:8080",
            AI_STT_MODEL="large",
        )
    )
    assert stt.modele is None and "modèle" not in str(stt)
    stt, llm = registre.verifier_configuration(reglages(**_stt_ue(), **_llm_ue()))
    assert str(stt) == "transcription compatible_openai (ue, modèle whisper-large-v3)"
    assert str(llm) == "extraction compatible_openai (ue, modèle mistral-small)"
