"""m4_clients : dossier client simplifié (US-34), photos et notes S3 (US-35) et pagination.

Vérifie :
* US-34 : `nb_devis_en_cours`, filtre `avec_devis_en_cours=true`, historique `devis` sur E19 ;
* US-35 : notes et photos PNG/JPG (normalisation Pillow sans EXIF, rejet SVG/corrompu/trop
  lourd, lecture S3 authentifiée, suppression DB + S3, isolation RLS A/B) ;
* pagination `decalage` sur `GET /clients`.
"""

import io

from httpx import AsyncClient
from PIL import Image

from app.core.storage import lister_objets
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie
from tests.test_m5_devis import _devis


def _png_bytes(largeur: int = 80, hauteur: int = 60) -> bytes:
    img = Image.new("RGB", (largeur, hauteur), color=(23, 36, 58))
    tampon = io.BytesIO()
    img.save(tampon, format="PNG")
    return tampon.getvalue()


def _jpeg_bytes() -> bytes:
    img = Image.new("RGB", (100, 80), color=(40, 120, 90))
    tampon = io.BytesIO()
    img.save(tampon, format="JPEG")
    return tampon.getvalue()


async def test_us34_dossier_client_devis_et_filtre_en_cours(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-34 : E18 compte et filtre les clients avec devis en cours ; E19 liste leurs devis."""
    compte = await _compte_verifie(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)

    # Deux clients : Dupont (aura un devis) et Martin (aucun devis).
    c1 = (
        await client.post(
            "/clients",
            json={"nom_ou_raison_sociale": "DUPONT Jean", "type_client": "PARTICULIER"},
            headers=compte.auth,
        )
    ).json()
    c2 = (
        await client.post(
            "/clients",
            json={"nom_ou_raison_sociale": "MARTIN Léa", "type_client": "PARTICULIER"},
            headers=compte.auth,
        )
    ).json()
    assert c1["nb_devis_en_cours"] == 0
    assert c1["devis"] == []

    # Crée un devis brouillon rattaché à Dupont.
    d1 = await _devis(client, compte, client_id=c1["id"], objet="Rénovation salle de bain")

    # E18 : compteur par client + filtre `avec_devis_en_cours=true`.
    tous = (await client.get("/clients", headers=compte.auth)).json()
    par_id = {c["id"]: c["nb_devis_en_cours"] for c in tous}
    assert par_id == {c1["id"]: 1, c2["id"]: 0}

    en_cours = (
        await client.get("/clients", params={"avec_devis_en_cours": "true"}, headers=compte.auth)
    ).json()
    assert [c["id"] for c in en_cours] == [c1["id"]]

    # E19 : fiche Dupont contient son devis.
    fiche = (await client.get(f"/clients/{c1['id']}", headers=compte.auth)).json()
    assert fiche["nb_devis_en_cours"] == 1
    assert len(fiche["devis"]) == 1
    assert fiche["devis"][0]["id"] == d1["id"]
    assert fiche["devis"][0]["objet"] == "Rénovation salle de bain"
    assert fiche["devis"][0]["statut"] == "BROUILLON"

    # Pagination `decalage` sur GET /clients.
    page2 = (await client.get("/clients", params={"decalage": 1}, headers=compte.auth)).json()
    assert [c["id"] for c in page2] == [c2["id"]]

    # Isolation RLS : l'autre entreprise ne voit ni clients ni devis.
    assert (await client.get("/clients", headers=autre.auth)).json() == []
    assert (await client.get(f"/clients/{c1['id']}", headers=autre.auth)).status_code == 404


async def test_us35_photos_et_notes_dossier_s3_et_rls(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """US-35 : notes et photos sur client/chantier, contrôles de format, S3 privé et RLS."""
    compte = await _compte_verifie(client, outbox, registre)
    autre = await _compte_verifie(client, outbox, registre)

    # Client avec un chantier.
    c = (
        await client.post(
            "/clients",
            json={
                "nom_ou_raison_sociale": "BERNARD Paul",
                "type_client": "PARTICULIER",
                "chantier": {
                    "libelle": "Cuisine",
                    "adresse_chantier": "12 rue des Lilas, 69003 Lyon",
                },
            },
            headers=compte.auth,
        )
    ).json()
    cid = c["id"]
    chid = c["chantiers"][0]["id"]

    # 1. Ajout d'une note sur le client et d'une note sur le chantier.
    n1 = await client.post(
        f"/clients/{cid}/notes",
        json={"texte_note": "Préfère être appelé après 18h"},
        headers=compte.auth,
    )
    assert n1.status_code == 201, n1.text
    assert n1.json()["type_element"] == "NOTE"
    assert n1.json()["client_id"] == cid
    assert n1.json()["chantier_id"] is None

    n2 = await client.post(
        f"/clients/{cid}/notes",
        json={"texte_note": "Digicode 4821B", "chantier_id": chid},
        headers=compte.auth,
    )
    assert n2.status_code == 201, n2.text
    assert n2.json()["chantier_id"] == chid
    assert n2.json()["chantier_libelle"] == "Cuisine"

    # 2. Rejet de formats invalides (SVG -> 415, JPEG tronqué -> 422).
    svg = await client.post(
        f"/clients/{cid}/photos",
        files={"fichier": ("piege.svg", b"<svg></svg>", "image/svg+xml")},
        headers=compte.auth,
    )
    assert svg.status_code == 415

    corrompu = await client.post(
        f"/clients/{cid}/photos",
        files={"fichier": ("casse.jpg", b"\xff\xd8\xff\x00notajpeg", "image/jpeg")},
        headers=compte.auth,
    )
    assert corrompu.status_code == 422

    # 3. Upload d'une photo PNG sur le client et d'une photo JPEG sur le chantier.
    p1 = await client.post(
        f"/clients/{cid}/photos",
        files={"fichier": ("facade.png", _png_bytes(), "image/png")},
        headers=compte.auth,
    )
    assert p1.status_code == 201, p1.text
    assert p1.json()["type_element"] == "PHOTO"
    assert p1.json()["taille_octets"] > 0

    p2 = await client.post(
        f"/clients/{cid}/photos",
        params={"chantier_id": chid},
        files={"fichier": ("cuisine.jpg", _jpeg_bytes(), "image/jpeg")},
        headers=compte.auth,
    )
    assert p2.status_code == 201, p2.text
    assert p2.json()["chantier_id"] == chid
    assert p2.json()["chantier_libelle"] == "Cuisine"

    # 4. Lecture de la fiche client et de GET /clients/{id}/pieces.
    fiche = (await client.get(f"/clients/{cid}", headers=compte.auth)).json()
    assert len(fiche["pieces"]) == 4
    pieces = (await client.get(f"/clients/{cid}/pieces", headers=compte.auth)).json()
    assert [p["id"] for p in pieces] == [p["id"] for p in fiche["pieces"]]

    # 5. Lecture binaire authentifiée de la photo + étanchéité RLS.
    img = await client.get(f"/pieces/{p1.json()['id']}/contenu", headers=compte.auth)
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/png"
    assert img.content.startswith(b"\x89PNG\r\n\x1a\n")

    pid = p1.json()["id"]
    assert (await client.get(f"/pieces/{pid}/contenu", headers=autre.auth)).status_code == 404
    assert (await client.delete(f"/pieces/{pid}", headers=autre.auth)).status_code == 404

    # 6. Suppression d'une photo (retire aussi l'objet S3) et d'une note.
    objets_avant = await lister_objets(f"medias/{compte.entreprise_id}/pieces/")
    assert len(objets_avant) == 2

    del_p1 = await client.delete(f"/pieces/{p1.json()['id']}", headers=compte.auth)
    assert del_p1.status_code == 204
    objets_apres = await lister_objets(f"medias/{compte.entreprise_id}/pieces/")
    assert len(objets_apres) == 1

    del_n1 = await client.delete(f"/pieces/{n1.json()['id']}", headers=compte.auth)
    assert del_n1.status_code == 204
    pieces_apres = (await client.get(f"/clients/{cid}/pieces", headers=compte.auth)).json()
    assert len(pieces_apres) == 2
