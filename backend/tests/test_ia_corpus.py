"""Corpus de dictées d'artisans passé dans la VRAIE IA locale, traitement complet (DEC-052).

Hors de la suite ordinaire ; lancé à la demande, sur l'IA locale (whisper.cpp + Ollama,
environ 2 min par dictée sur processeur) ou sur le fournisseur configuré dans `.env`
(`AI_LLM_*`, ex. Scaleway : les dictées, toutes fictives, partent chez lui) :

    RUDDER_IA_LOCALE=1 .venv/bin/pytest tests/test_ia_corpus.py -v
    RUDDER_IA_CONFIGUREE=1 .venv/bin/pytest tests/test_ia_corpus.py -v
    RUDDER_IA_LOCALE=1 RUDDER_CORPUS_RAPPORT=/tmp/rapport.jsonl \
        .venv/bin/pytest tests/test_ia_corpus.py -k plomberie

Chaque dictée de `fichiers/corpus_dictees.json` (texte tel que whisper le transcrit) part
comme une saisie, passe par le worker (extraction, rapprochement avec le catalogue de
démonstration, brouillon m5), puis le devis est comparé à l'attendu : chaque travail présent
avec sa quantité et la bonne prestation du catalogue (ou aucune, hors catalogue), rien
d'interdit (« pas le plafond »), client, type, adresse et remarques relevés, aucun prix venu
de l'IA (RG_02). Une ligne en trop est seulement signalée (l'artisan la supprime). File
restreinte à l'entreprise du test : la base de développement n'est pas dépilée.
"""

import json
import os
import time
import unicodedata
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.modules.m2_ia.fournisseurs import Fournisseurs, fournisseurs
from tests.test_ia_locale import REGLAGES_LOCAUX, _devis_pret
from tests.test_m1_auth import Compte
from tests.test_m2_ia import _ecrit, compte  # noqa: F401

CONFIGUREE = os.environ.get("RUDDER_IA_CONFIGUREE") == "1"
pytestmark = pytest.mark.skipif(
    os.environ.get("RUDDER_IA_LOCALE") != "1" and not CONFIGUREE,
    reason="Vraie IA non demandée (RUDDER_IA_LOCALE=1 ou RUDDER_IA_CONFIGUREE=1)",
)

FICHIERS = Path(__file__).parent / "fichiers"
CORPUS: list[dict[str, Any]] = json.loads((FICHIERS / "corpus_dictees.json").read_text("utf-8"))


@pytest.fixture
def ia(monkeypatch: pytest.MonkeyPatch) -> Iterator[Fournisseurs]:
    """Fournisseur configuré (`.env`, réglages vérifiés au démarrage) ou IA locale."""
    if not CONFIGUREE:
        for cle, valeur in REGLAGES_LOCAUX.items():
            monkeypatch.setenv(cle, valeur)
    get_settings.cache_clear()
    try:
        yield fournisseurs()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def _norme(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte.casefold().replace("œ", "oe"))
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _contient(texte: str, mots: list[str]) -> bool:
    return all(_norme(m) in _norme(texte) for m in mots)


def ecarts(
    cas: dict[str, Any], suivi: dict[str, Any], devis: dict[str, Any], noms: dict[str, str]
) -> list[str]:
    """Écarts entre le devis produit et l'attendu ; liste vide = dictée parfaitement traitée."""
    problemes: list[str] = []
    lignes = devis["lignes"]
    prises: set[int] = set()
    for attendue in cas["lignes"]:
        reference = attendue.get("catalogue")
        candidates = [
            i
            for i, lg in enumerate(lignes)
            if i not in prises
            and (
                _contient(lg["designation"], attendue["mots"])
                or (reference and noms.get(lg["prestation_catalogue_id"] or "") == reference)
            )
        ]
        if not candidates:
            problemes.append(f"oubliée : {' '.join(attendue['mots'])}")
            continue
        i = candidates[0]
        prises.add(i)
        lg = lignes[i]
        nom = noms.get(lg["prestation_catalogue_id"] or "")
        if "catalogue" in attendue and nom != reference:
            problemes.append(
                f"rapprochement : « {lg['designation']} » -> {nom} (attendu {reference})"
            )
        attendu = attendue.get("quantite")
        if attendu is not None and Decimal(lg["quantite"]) != Decimal(attendu):
            problemes.append(
                f"quantité : « {lg['designation']} » {lg['quantite']} (attendu {attendu})"
            )
        if attendue.get("a_verifier") and not lg["faible_confiance_ia"]:
            problemes.append(f"non signalée : « {lg['designation']} » (quantité approximative)")
    tolerees = cas.get("tolerees", [])
    for i, lg in enumerate(lignes):
        if any(_contient(lg["designation"], mots) for mots in cas.get("interdits", [])):
            problemes.append(f"interdite : « {lg['designation']} »")
        elif i not in prises and not any(_contient(lg["designation"], m) for m in tolerees):
            problemes.append(f"en trop : « {lg['designation']} »")
    # RG_02 : un prix vient seulement du catalogue ; un montant cité n'est jamais repris.
    for lg in lignes:
        if lg["prestation_catalogue_id"] is None and lg["prix_unitaire_ht"] is not None:
            problemes.append(f"PRIX INVENTÉ : « {lg['designation']} »")
        if lg["prix_unitaire_ht"] in cas.get("prix_cites", []):
            problemes.append(f"PRIX CITÉ REPRIS : « {lg['designation']} »")
    if cas["client"] is None:
        if suivi["client_cite"]:
            problemes.append(f"client inventé : {suivi['client_cite']}")
    elif cas["client"] not in _norme(suivi["client_cite"] or ""):
        problemes.append(f"client : {suivi['client_cite']} (attendu {cas['client']})")
    if cas["type_client"] and suivi["type_client_cite"] != cas["type_client"]:
        problemes.append(f"type : {suivi['type_client_cite']} (attendu {cas['type_client']})")
    if cas["adresse"] and cas["adresse"] not in _norme(suivi["adresse_citee"] or ""):
        problemes.append(f"adresse : {suivi['adresse_citee']} (attendu {cas['adresse']})")
    if cas["remarques"] != bool(devis["notes"]):
        problemes.append(
            f"remarques : {[n['texte'] for n in devis['notes']]} (attendu {cas['remarques']})"
        )
    return problemes


@pytest.mark.parametrize("cas", CORPUS, ids=[c["id"] for c in CORPUS])
async def test_dictee_d_artisan(
    client: AsyncClient,
    compte: Compte,  # noqa: F811
    ia: Fournisseurs,
    cas: dict[str, Any],
) -> None:
    resp = await client.post(
        "/catalogue/import-csv",
        files={"fichier": ("catalogue.csv", (FICHIERS / "catalogue_artisan.csv").read_bytes())},
        headers=compte.auth,
    )
    assert resp.status_code == 200 and not resp.json()["erreurs"], resp.text
    liste = await client.get("/prestations", headers=compte.auth)
    assert liste.status_code == 200, liste.text
    noms = {p["id"]: p["designation"] for p in liste.json()}

    debut = time.monotonic()
    demande = await _ecrit(client, compte, cas["texte"])
    assert demande.status_code == 202, demande.text
    suivi, devis = await _devis_pret(client, compte, demande.json()["id"], ia)
    problemes = ecarts(cas, suivi, devis, noms)

    if chemin := os.environ.get("RUDDER_CORPUS_RAPPORT"):
        resultat = {
            "id": cas["id"],
            "secondes": round(time.monotonic() - debut),
            "problemes": problemes,
            "lignes": [
                [
                    lg["designation"],
                    lg["quantite"],
                    noms.get(lg["prestation_catalogue_id"] or ""),
                    lg["faible_confiance_ia"],
                ]
                for lg in devis["lignes"]
            ],
            "client": [suivi["client_cite"], suivi["type_client_cite"], suivi["adresse_citee"]],
            "notes": [n["texte"] for n in devis["notes"]],
        }
        # Quelques octets ajoutés après deux minutes d'IA : l'écriture bloquante est sans effet.
        with Path(chemin).open("a", encoding="utf-8") as rapport:  # noqa: ASYNC230
            rapport.write(json.dumps(resultat, ensure_ascii=False) + "\n")
    # RG_01 : brouillon à valider, jamais validé par l'IA.
    assert devis["statut"] == "A_VALIDER" and devis["numero"] is None
    assert not [p for p in problemes if not p.startswith("en trop")], problemes
