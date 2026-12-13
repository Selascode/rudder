"""Tests de levée des derniers « Bientôt » (DEC-059) :
- US-13 : lecture audio d'une dictée vocale (GET /demandes/{id}/audio)
- US-32 : motif de refus et réponse publique via lien de partage
- Acomptes (Decimal RG_03, snapshot PDF), autres assurances, copie confirmée (E15)
- US-28 : analyse PDF catalogue ; US-21 : suggestions d'oublis (RG_02)
- Sirene : client officiel Annuaire des Entreprises (transport simulé)
- Back-office : recherche journal, contacter pilote, notifications, paramètres/membres
"""

from decimal import Decimal
from uuid import uuid4

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.database import backoffice_transaction
from app.core.sirene import rechercher_siret, siret_luhn_valide
from app.modules.m7_backoffice.app import app as app_bo
from tests.conftest import OutboxEmailSender, RegistreComptes, ip_aleatoire, owner_transaction
from tests.test_m1_auth import _compte_verifie
from tests.test_m5_devis import _client, _compte_pret, _devis, _devis_valide


def _pdf_minimal_avec_texte(lignes: list[str]) -> bytes:
    """PDF minimal valide contenant du texte lisible par pypdf."""
    corps_texte = " ".join(f"({lg}) Tj T* " for lg in lignes)
    flux = f"BT /F1 12 Tf 50 750 Td 16 TL {corps_texte}ET".encode("latin-1")
    objets = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(flux)} >> stream\n".encode("ascii")
        + flux
        + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objets:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)


async def test_sirene_annuaire_entreprises_simule() -> None:
    assert siret_luhn_valide("73282932000074") is True
    assert siret_luhn_valide("73282932000075") is False

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.params["q"] == "73282932000074"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "siren": "732829320",
                        "nom_complet": "ATELIER LEMOINE SARL",
                        "nature_juridique": "5499",
                        "etat_administratif": "A",
                        "siege": {
                            "siret": "73282932000074",
                            "activite_principale": "43.22A",
                            "adresse": "12 RUE DES LILAS 69003 LYON",
                        },
                    }
                ]
            },
        )

    info = await rechercher_siret("732 829 320 00074", transport=httpx.MockTransport(handler))
    assert info.nom_commercial == "ATELIER LEMOINE SARL"
    assert info.forme_juridique == "SARL"
    assert info.code_ape == "4322A"
    assert info.adresse_siege == "12 RUE DES LILAS 69003 LYON"
    assert info.actif is True


async def test_autres_assurances_acompte_reponse_publique_et_copie_acceptee(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_pret(client, outbox, registre)
    # 1. Autres assurances + acompte par défaut sur l'entreprise.
    r_patch = await client.patch(
        "/entreprise",
        headers=a.auth,
        json={
            "autres_assurances": [
                {"type": "RC_PRO", "assureur": "AXA Pro", "numero": "RC-9988"},
                {"type": "MULTIRISQUE", "assureur": "MAAF", "numero": "MR-1122"},
            ],
            "acompte_pourcentage_defaut": "30",
        },
    )
    assert r_patch.status_code == 200, r_patch.text
    ent = r_patch.json()
    assert len(ent["autres_assurances"]) == 2
    assert Decimal(ent["acompte_pourcentage_defaut"]) == Decimal("30.00")

    # 2. Devis validé : acompte figé en Decimal (30 % de 120.00 TTC = 36.00 TTC).
    cli = await _client(client, a)
    devis = await _devis_valide(client, a, cli["id"])
    assert Decimal(devis["acompte_pourcentage"]) == Decimal("30.00")
    assert Decimal(devis["montant_acompte_ttc"]) == Decimal("36.00")
    assert Decimal(str(devis["snapshot_legal"]["montant_acompte_ttc"])) == Decimal("36.00")

    # 3. Envoi par lien partagé → page publique info + réponse REFUSE avec motif.
    r_env = await client.post(
        f"/devis/{devis['id']}/envoyer",
        headers=a.auth,
        json={"canal": "LIEN_PARTAGE"},
    )
    assert r_env.status_code == 200, r_env.text
    jeton = r_env.json()["lien"].rsplit("/", 1)[-1]

    r_info = await client.get(f"/public/devis/{jeton}/info")
    assert r_info.status_code == 200, r_info.text
    assert r_info.json()["statut"] == "ENVOYE"
    assert Decimal(r_info.json()["montant_acompte_ttc"]) == Decimal("36.00")

    r_rep = await client.post(
        f"/public/devis/{jeton}/reponse",
        json={"decision": "REFUSE", "motif": "Budget trop élevé cette année"},
    )
    assert r_rep.status_code == 200, r_rep.text
    assert r_rep.json()["statut"] == "REFUSE"
    assert r_rep.json()["motif_refus"] == "Budget trop élevé cette année"

    # Deuxième réponse refusée (409).
    assert (
        await client.post(f"/public/devis/{jeton}/reponse", json={"decision": "ACCEPTE"})
    ).status_code == 409

    # L'artisan lit bien le motif sur la fiche du devis.
    d_lu = (await client.get(f"/devis/{devis['id']}", headers=a.auth)).json()
    assert d_lu["motif_refus"] == "Budget trop élevé cette année"

    # 4. Devis accepté via lien public + envoi de la copie confirmée par e-mail.
    devis2 = await _devis_valide(client, a, cli["id"])
    r_env2 = await client.post(
        f"/devis/{devis2['id']}/envoyer",
        headers=a.auth,
        json={"canal": "LIEN_PARTAGE"},
    )
    jeton2 = r_env2.json()["lien"].rsplit("/", 1)[-1]
    assert (
        await client.post(f"/public/devis/{jeton2}/reponse", json={"decision": "ACCEPTE"})
    ).status_code == 200

    avant = outbox.nombre("client@exemple.fr")
    r_copie = await client.post(
        f"/devis/{devis2['id']}/copie-acceptee",
        headers=a.auth,
        json={"destinataire": "client@exemple.fr"},
    )
    assert r_copie.status_code == 200, r_copie.text
    assert outbox.nombre("client@exemple.fr") == avant + 1


async def test_import_pdf_catalogue_et_suggestions_oublis_rg02(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    pdf = _pdf_minimal_avec_texte(
        [
            "Pose carrelage sol ; 45.00 / m2",
            "Main d oeuvre peinture ; 55,50 / h",
        ]
    )
    r_pdf = await client.post(
        "/catalogue/import-pdf/analyser",
        headers=a.auth,
        files={"fichier": ("tarifs.pdf", pdf, "application/pdf")},
    )
    assert r_pdf.status_code == 200, r_pdf.text
    propositions = r_pdf.json()
    assert len(propositions) >= 1
    assert any("carrelage" in p["designation"].lower() for p in propositions)

    # Suggestions d'oublis sur un devis de carrelage : zéro prix inventé hors catalogue (RG_02).
    devis = await _devis(
        client,
        a,
        objet="Pose carrelage cuisine",
        lignes=[
            {
                "designation": "Pose de carrelage 60x60",
                "type_ligne": "MAIN_OEUVRE",
                "unite": "M2",
                "quantite": "20",
                "prix_unitaire_ht": "45.00",
                "taux_tva": "20.00",
            }
        ],
    )
    r_sugg = await client.get(f"/devis/{devis['id']}/suggestions-oublis", headers=a.auth)
    assert r_sugg.status_code == 200, r_sugg.text
    suggs = r_sugg.json()
    assert len(suggs) >= 1
    for s in suggs:
        if s["prestation_id"] is None:
            assert s["prix_unitaire_ht"] is None  # RG_02 : jamais de prix inventé


async def test_audio_demande_et_backoffice_notifications_journal_parametres(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    # Accepter le consentement IA et déposer un vocal minimal WebM.
    await client.post(
        "/consentements",
        headers=a.auth,
        json={"type_consentement": "TRAITEMENT_VOCAL_IA", "version_document": "2026-11"},
    )
    webm = b"\x1a\x45\xdf\xa3" + b"\x00" * 32
    r_dep = await client.post(
        "/demandes",
        headers=a.auth,
        data={
            "idempotency_key": str(uuid4()),
            "type_source": "VOCAL",
            "duree_secondes": "5",
        },
        files={"fichier": ("dictee.webm", webm, "audio/webm")},
    )
    assert r_dep.status_code == 202, r_dep.text
    did = r_dep.json()["id"]
    r_aud = await client.get(f"/demandes/{did}/audio", headers=a.auth)
    assert r_aud.status_code == 200
    assert r_aud.content == webm

    # Back-office : créer un membre jetable et vérifier notifications, membres, profil, journal?q=.
    from app.core.security import hash_password
    from app.modules.m7_backoffice import repository as bo_repo
    from app.modules.m7_backoffice import securite as bo_sec
    from app.modules.m7_backoffice import totp as bo_totp

    email_bo = f"bo-fin-{uuid4().hex[:8]}@rudder-tests.example.com"
    secret = bo_totp.generer_secret()
    async with backoffice_transaction() as s:
        mid = await bo_repo.creer_membre(
            s,
            email=email_bo,
            nom_affiche="Test Equipe",
            password_hash=await hash_password("MotDePasseEquipe123!"),
            totp_secret=secret,
        )
    try:
        jeton, _ = bo_sec.creer_jeton(mid)
        headers_bo = {"Authorization": f"Bearer {jeton}"}
        async with AsyncClient(
            transport=ASGITransport(app=app_bo, client=(ip_aleatoire(), 4242)), base_url="http://bo"
        ) as cbo:
            r_notifs = await cbo.get("/admin/notifications", headers=headers_bo)
            assert r_notifs.status_code == 200
            assert "non_lues" in r_notifs.json()

            r_lues = await cbo.post("/admin/notifications/lues", headers=headers_bo)
            assert r_lues.status_code == 204

            r_membres = await cbo.get("/admin/membres", headers=headers_bo)
            assert r_membres.status_code == 200
            assert any(m["email"] == email_bo for m in r_membres.json())

            r_moi = await cbo.patch(
                "/admin/moi", headers=headers_bo, json={"nom_affiche": "Equipe Renommee"}
            )
            assert r_moi.status_code == 200
            assert r_moi.json()["nom_affiche"] == "Equipe Renommee"

            r_j = await cbo.get("/admin/journal", headers=headers_bo, params={"q": "pilote"})
            assert r_j.status_code == 200
    finally:
        async with owner_transaction() as s:
            await s.execute(text("DELETE FROM membre_equipe WHERE id = :id"), {"id": mid})
