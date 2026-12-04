"""Essai de bout en bout avec une VRAIE IA locale (DEC-048) : whisper.cpp + Ollama.

Hors de la suite ordinaire (lent, dépend des modèles installés) ; lancé à la demande :

    RUDDER_IA_LOCALE=1 .venv/bin/pytest tests/test_ia_locale.py -v

Mêmes réglages que `scripts/worker_ia_locale.sh`. Les réponses d'un modèle varient : seuls
les invariants sont vérifiés (RG_01, RG_02, prestations du catalogue retrouvées, client et
adresse relevés, mots déformés compris : DEC-049), pas le mot à mot. File restreinte à
l'entreprise du test : la base de développement n'est pas dépilée.
"""

import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.modules.m2_ia import worker
from app.modules.m2_ia.fournisseurs import Fournisseurs, fournisseurs
from tests.test_m1_auth import Compte
from tests.test_m2_ia import _alias, _demande, _ecrit, _vocal, compte  # noqa: F401
from tests.test_m5_devis import _client, _ok, _prestation

pytestmark = pytest.mark.skipif(
    os.environ.get("RUDDER_IA_LOCALE") != "1",
    reason="IA locale non demandée (RUDDER_IA_LOCALE=1, whisper.cpp et Ollama lancés)",
)

# Voix de synthèse (piper, voix fr_FR « siwis »), aucune donnée réelle : texte de DICTEE_AUDIO.
AUDIO = Path(__file__).parent / "fichiers" / "dictee_synthetique.ogg"
DICTEE_AUDIO = (
    "Salle de bain pour monsieur Garnier, au 12 rue des Lilas à Nantes. Pose de carrelage sol "
    "sur douze mètres carrés, un meuble vasque, et l'évacuation des gravats."
)
REGLAGES_LOCAUX = {
    "AI_STT_PROVIDER": "whisper_cpp",
    "AI_STT_BASE_URL": f"http://127.0.0.1:{os.environ.get('WHISPER_PORT', '8090')}",
    "AI_LLM_PROVIDER": "compatible_openai",
    "AI_LLM_BASE_URL": "http://127.0.0.1:11434/v1",
    "AI_LLM_MODEL": os.environ.get("AI_LLM_MODEL", "qwen2.5:7b"),
    "AI_LLM_LOCALISATION": "local",
    "AI_LLM_SORTIE": "json_schema",
    "AI_TIMEOUT_SECONDS": "240",
    "AI_MAX_TENTATIVES": "2",
    "WORKER_BAIL_MINUTES": "20",
}


@pytest.fixture
def ia_locale(monkeypatch: pytest.MonkeyPatch) -> Iterator[Fournisseurs]:
    for cle, valeur in REGLAGES_LOCAUX.items():
        monkeypatch.setenv(cle, valeur)
    get_settings.cache_clear()
    try:
        yield fournisseurs()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


async def _catalogue(client: AsyncClient, compte: Compte) -> dict[str, Any]:  # noqa: F811
    carrelage = await _prestation(
        client,
        compte,
        designation="Pose de carrelage sol",
        type_ligne="MAIN_OEUVRE",
        unite="M2",
        prix_unitaire_ht="45.00",
    )
    await _alias(compte, carrelage["id"], "carrelage")
    gravats = await _prestation(
        client,
        compte,
        designation="Évacuation des gravats",
        type_ligne="FORFAIT",
        unite="FORFAIT",
        prix_unitaire_ht="180.00",
    )
    garnier = await _client(client, compte, nom_ou_raison_sociale="Garnier")
    return {"carrelage": carrelage, "gravats": gravats, "garnier": garnier}


async def _devis_pret(
    client: AsyncClient,
    compte: Compte,  # noqa: F811
    demande_id: str,
    f: Fournisseurs,
) -> tuple[dict[str, Any], dict[str, Any]]:
    reclamee = await worker.traiter_une_demande(f, entreprise_id=compte.entreprise_id)
    assert reclamee is not None and str(reclamee.demande_id) == demande_id
    suivi = await _demande(client, compte, demande_id)
    assert suivi["statut"] == "PRET", suivi.get("erreur_message")
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    return suivi, devis


def _verifier_devis(devis: dict[str, Any], catalogue: dict[str, Any]) -> None:
    # RG_01 : brouillon à valider, jamais validé par l'IA.
    assert devis["statut"] == "A_VALIDER" and devis["numero"] is None
    lignes = devis["lignes"]
    par_prestation = {lg["prestation_catalogue_id"]: lg for lg in lignes}
    # Prestations citées retrouvées dans le catalogue, prix et unité venus du catalogue.
    carrelage = par_prestation[catalogue["carrelage"]["id"]]
    assert Decimal(carrelage["quantite"]) == 12
    assert Decimal(carrelage["prix_unitaire_ht"]) == Decimal("45.00")
    assert catalogue["gravats"]["id"] in par_prestation
    # RG_02 : un prix n'existe que pour une ligne du catalogue ; le reste est « À renseigner ».
    for ligne in lignes:
        if ligne["prestation_catalogue_id"] is None:
            assert ligne["prix_unitaire_ht"] is None and ligne["prix_a_renseigner"], ligne
    # Le meuble vasque, hors catalogue, n'est ni oublié ni rattaché à une autre prestation.
    libres = [lg for lg in lignes if lg["prestation_catalogue_id"] is None]
    assert any("vasque" in lg["designation"].lower() for lg in libres), lignes


def _verifier_client(
    suivi: dict[str, Any], devis: dict[str, Any], catalogue: dict[str, Any]
) -> None:
    """Client cité, rattaché parce qu'il porte exactement ce nom ; adresse relevée (DEC-049)."""
    assert "garnier" in (suivi["client_cite"] or "").lower(), suivi["client_cite"]
    assert suivi["type_client_cite"] == "PARTICULIER"
    assert "lila" in (suivi["adresse_citee"] or "").lower(), suivi["adresse_citee"]
    assert devis["client_id"] == catalogue["garnier"]["id"]
    assert "garnier" not in (devis["objet"] or "").lower()  # objet sans nom de personne


async def test_saisie_ecrite_avec_ollama(
    client: AsyncClient,
    compte: Compte,  # noqa: F811
    ia_locale: Fournisseurs,
) -> None:
    catalogue = await _catalogue(client, compte)
    texte = (
        "Salle de bain chez M. Garnier, 12 rue des Lilas à Nantes. Pose de carrelage sol sur "
        "douze mètres carrés, un meuble vasque, et l'évacuation des gravats. Le client a parlé "
        "de 900 euros."
    )
    resp = await _ecrit(client, compte, texte)
    assert resp.status_code == 202, resp.text
    suivi, devis = await _devis_pret(client, compte, resp.json()["id"], ia_locale)
    _verifier_devis(devis, catalogue)
    _verifier_client(suivi, devis, catalogue)
    # Le montant cité par l'artisan n'est repris nulle part (RG_02).
    assert all(lg["prix_unitaire_ht"] != "900.00" for lg in devis["lignes"])


async def test_dictee_vocale_avec_whisper_et_ollama(
    client: AsyncClient,
    compte: Compte,  # noqa: F811
    ia_locale: Fournisseurs,
) -> None:
    catalogue = await _catalogue(client, compte)
    resp = await _vocal(client, compte, AUDIO.read_bytes(), duree=8)
    assert resp.status_code == 202, resp.text
    suivi, devis = await _devis_pret(client, compte, resp.json()["id"], ia_locale)
    transcription = suivi["texte"].lower()
    assert "carrelage" in transcription and "vasque" in transcription, suivi["texte"]
    _verifier_devis(devis, catalogue)
    _verifier_client(suivi, devis, catalogue)


async def test_mots_mal_transcrits_compris_par_l_ia(
    client: AsyncClient,
    compte: Compte,  # noqa: F811
    ia_locale: Fournisseurs,
) -> None:
    """Transcription déformée (« Pause », « Carlogges », « gras-vas ») : l'IA retrouve les
    prestations du catalogue et le signale à l'artisan (faible confiance)."""
    catalogue = await _catalogue(client, compte)
    texte = (
        "Pause de vingt mètres carrés de Carlogges pour M. Garnier, au 12 rue des Lila à "
        "Nantes, et l'évacuation des gras-vas."
    )
    resp = await _ecrit(client, compte, texte)
    assert resp.status_code == 202, resp.text
    suivi, devis = await _devis_pret(client, compte, resp.json()["id"], ia_locale)
    par_prestation = {lg["prestation_catalogue_id"]: lg for lg in devis["lignes"]}
    carrelage = par_prestation[catalogue["carrelage"]["id"]]
    assert Decimal(carrelage["quantite"]) == 20
    assert Decimal(carrelage["prix_unitaire_ht"]) == Decimal("45.00")
    assert catalogue["gravats"]["id"] in par_prestation
    assert devis["client_id"] == catalogue["garnier"]["id"]
    assert "lila" in (suivi["adresse_citee"] or "").lower()
