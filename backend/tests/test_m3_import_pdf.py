"""Import PDF de tarifs (US-28) : analyse sans écriture (RG_01), aucun prix inventé (RG_02),
montants Decimal en texte (RG_03) et isolation RLS (RG_06).
"""

import io

from httpx import AsyncClient
from pypdf import PdfWriter
from weasyprint import HTML

from app.modules.m3_catalogue.import_pdf import TAILLE_MAX_PDF_OCTETS
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie


def _pdf_texte(lignes: list[str]) -> bytes:
    """Construit un vrai PDF contenant les lignes fournies (encodage UTF-8 complet)."""
    paragraphes = "".join(f"<p>{ligne}</p>" for ligne in lignes)
    html = f"<!doctype html><html><body>{paragraphes}</body></html>"
    return bytes(HTML(string=html).write_pdf())


def _pdf_vierge() -> bytes:
    ecrivain = PdfWriter()
    ecrivain.add_blank_page(width=595, height=842)
    tampon = io.BytesIO()
    ecrivain.write(tampon)
    return tampon.getvalue()


async def test_import_pdf_analyser_sans_ecriture_puis_valider_rg01_rg02_rg06(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte_a = await _compte_verifie(client, outbox, registre)
    compte_b = await _compte_verifie(client, outbox, registre)

    pdf = _pdf_texte(
        [
            "GRILLE TARIFAIRE 2026 — SIRET 123 456 789 00012",
            "Désignation | Type | Unité | Prix HT",
            "Pose de carrelage grès cérame | Main-d'œuvre | m² | 48,50 € HT",
            "Main d'œuvre horaire plomberie 65 €/h",
            "Remplacement chauffe-eau 200L - Forfait - 850,00 €",
            "Pose plinthes assorties | Main-d'œuvre | ml | Sur devis",
            "Total HT : 963,50 €",
            "TVA 20% : 192,70 €",
            "Page 1 / 1",
        ]
    )

    # Étape 1 : analyse pure, aucune écriture en base (RG_01).
    res = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("tarifs-2026.pdf", pdf, "application/pdf")},
        headers=compte_a.auth,
    )
    assert res.status_code == 200, res.text
    apercu = res.json()
    assert apercu["nb_pages"] == 1
    assert len(apercu["lignes"]) == 4

    par_nom = {lg["designation"]: lg for lg in apercu["lignes"]}
    carrelage = par_nom["Pose de carrelage grès cérame"]
    assert carrelage["type_ligne"] == "MAIN_OEUVRE"
    assert carrelage["unite"] == "M2"
    assert carrelage["prix_unitaire_ht"] == "48.50"
    assert carrelage["confiance"] == "HAUTE"

    plomberie = par_nom["Main d'œuvre horaire plomberie"]
    assert plomberie["unite"] == "HEURE"
    assert plomberie["prix_unitaire_ht"] == "65"

    chauffe_eau = par_nom["Remplacement chauffe-eau 200L"]
    assert chauffe_eau["type_ligne"] == "FORFAIT"
    assert chauffe_eau["unite"] == "FORFAIT"
    assert chauffe_eau["prix_unitaire_ht"] == "850.00"

    # RG_02 : une ligne « Sur devis » reste sans prix et marquée « À vérifier ».
    plinthes = par_nom["Pose plinthes assorties"]
    assert plinthes["unite"] == "ML"
    assert plinthes["prix_unitaire_ht"] is None
    assert plinthes["confiance"] == "A_VERIFIER"
    assert any("sans prix" in a for a in apercu["avertissements"])

    # Aucune prestation créée avant la validation explicite de l'artisan (RG_01).
    avant = (await client.get("/prestations", headers=compte_a.auth)).json()
    assert avant == []

    # Étape 2 : l'artisan ajuste et valide explicitement sa sélection (incluant un doublon).
    val = await client.post(
        "/catalogue/import-pdf/valider",
        json={
            "prestations": [
                {
                    "designation": "Pose de carrelage grès cérame",
                    "type_ligne": "MAIN_OEUVRE",
                    "unite": "M2",
                    "prix_unitaire_ht": "49.00",
                    "metier": "CARRELAGE",
                },
                {
                    "designation": "Pose plinthes assorties",
                    "type_ligne": "MAIN_OEUVRE",
                    "unite": "ML",
                    "prix_unitaire_ht": None,
                    "metier": "CARRELAGE",
                },
                {
                    "designation": "pose de carrelage grès cérame",
                    "type_ligne": "MAIN_OEUVRE",
                    "unite": "M2",
                    "prix_unitaire_ht": "55.00",
                },
            ]
        },
        headers=compte_a.auth,
    )
    assert val.status_code == 200, val.text
    rapport = val.json()
    assert rapport["nb_importees"] == 2
    assert rapport["nb_mises_a_jour"] == 0
    assert len(rapport["erreurs"]) == 1
    assert rapport["erreurs"][0]["numero_ligne"] == 3

    # Vérification catalogue + RG_02 + RG_06 (isolation A/B).
    liste_a = (await client.get("/prestations", headers=compte_a.auth)).json()
    assert len(liste_a) == 2
    par_a = {p["designation"]: p for p in liste_a}
    assert par_a["Pose de carrelage grès cérame"]["prix_unitaire_ht"] == "49.00"
    assert par_a["Pose de carrelage grès cérame"]["metier"] == "CARRELAGE"
    assert par_a["Pose plinthes assorties"]["prix_unitaire_ht"] is None
    assert par_a["Pose plinthes assorties"]["prix_a_confirmer"] is True
    assert (await client.get("/prestations", headers=compte_b.auth)).json() == []

    # Un second import sans prix ne doit jamais effacer le prix existant (49.00 conservé).
    val2 = await client.post(
        "/catalogue/import-pdf/valider",
        json={
            "prestations": [
                {
                    "designation": "Pose de carrelage grès cérame",
                    "type_ligne": "MAIN_OEUVRE",
                    "unite": "M2",
                    "prix_unitaire_ht": None,
                }
            ]
        },
        headers=compte_a.auth,
    )
    assert val2.status_code == 200, val2.text
    assert val2.json()["nb_mises_a_jour"] == 1
    liste_a2 = (await client.get("/prestations", headers=compte_a.auth)).json()
    par_a2 = {p["designation"]: p for p in liste_a2}
    assert par_a2["Pose de carrelage grès cérame"]["prix_unitaire_ht"] == "49.00"


async def test_import_pdf_erreurs_format_taille_scan_et_rg03(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)

    # Non authentifié -> 401.
    r_unauth = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("tarifs.pdf", _pdf_vierge(), "application/pdf")},
    )
    assert r_unauth.status_code == 401

    # Mauvaise signature -> 415.
    r_sig = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("faux.pdf", b"pas un pdf", "application/pdf")},
        headers=compte.auth,
    )
    assert r_sig.status_code == 415

    # Trop volumineux (> 5 Mo) -> 413.
    gros = b"%PDF-1.7\n" + b"0" * TAILLE_MAX_PDF_OCTETS
    r_big = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("gros.pdf", gros, "application/pdf")},
        headers=compte.auth,
    )
    assert r_big.status_code == 413

    # PDF vierge / scanné sans texte -> 422 explicite.
    r_scan = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("scan.pdf", _pdf_vierge(), "application/pdf")},
        headers=compte.auth,
    )
    assert r_scan.status_code == 422
    assert "scanné" in r_scan.json()["detail"]

    # PDF corrompu -> 422.
    r_corrupt = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("casse.pdf", b"%PDF-1.4\ncorrompu", "application/pdf")},
        headers=compte.auth,
    )
    assert r_corrupt.status_code == 422

    # PDF sans ligne tarifaire -> 422.
    mentions = _pdf_texte(["Conditions générales", "SIRET 123"])
    r_vide = await client.post(
        "/catalogue/import-pdf/analyser",
        files={"fichier": ("mentions.pdf", mentions, "application/pdf")},
        headers=compte.auth,
    )
    assert r_vide.status_code == 422

    # RG_03 : nombre JSON refusé sur /valider (texte obligatoire).
    r_float = await client.post(
        "/catalogue/import-pdf/valider",
        json={
            "prestations": [
                {
                    "designation": "Test flottant",
                    "type_ligne": "MAIN_OEUVRE",
                    "unite": "M2",
                    "prix_unitaire_ht": 45.5,
                }
            ]
        },
        headers=compte.auth,
    )
    assert r_float.status_code == 422
