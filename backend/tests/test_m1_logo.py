"""Logo de l'entreprise (US-04, DEC-034) : `PUT`, `GET` et `DELETE /entreprise/logo`.

Sur le vrai MinIO local : formats acceptés et réencodés sans métadonnées, refus (type,
poids, bombe de décompression, fichier tronqué), remplacement sans suppression de l'ancien
objet (RG_05), retrait, réservation au propriétaire, et isolation entre deux entreprises :
la clé S3 dérive toujours du contexte tenant, jamais d'une donnée du client.
"""

import io
from collections.abc import AsyncIterator, Iterator
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from app.core import storage
from app.core.config import get_settings
from app.core.database import tenant_transaction
from app.modules.m1_auth import contrat
from app.modules.m1_auth.logo import TAILLE_MAX_OCTETS, normaliser_logo
from app.modules.m1_auth.service import prefixe_logo
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import Compte, _compte_verifie, _login, _sql_backoffice

SECRET = b"SECRET-CACHE"


# ---------------------------------------------------------------------------
# Fichiers de test
# ---------------------------------------------------------------------------


def _png(taille: tuple[int, int] = (2400, 600), mode: str = "RGBA") -> bytes:
    """PNG portant un bloc texte, un profil ICC et des octets ajoutés après l'image."""
    info = PngInfo()
    info.add_text("Comment", SECRET.decode())
    sortie = io.BytesIO()
    Image.new(mode, taille, (31, 138, 114, 255) if mode == "RGBA" else 0).save(
        sortie, "PNG", pnginfo=info, icc_profile=SECRET * 8
    )
    return sortie.getvalue() + SECRET


def _jpeg_gps() -> bytes:
    """Photo 1600×1000 avec EXIF (GPS, appareil) et orientation 6 (rotation de 90°)."""
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation
    exif[0x010F] = SECRET.decode()  # Make
    exif.get_ifd(0x8825)[2] = (48.0, 51.0, 24.0)  # GPSLatitude
    sortie = io.BytesIO()
    Image.new("RGB", (1600, 1000), (200, 30, 30)).save(sortie, "JPEG", exif=exif.tobytes())
    return sortie.getvalue()


def _bombe() -> bytes:
    """PNG noir et blanc de 6000×6000 (36 Mpx) : quelques Ko compressés."""
    sortie = io.BytesIO()
    Image.new("1", (6000, 6000)).save(sortie, "PNG")
    return sortie.getvalue()


def _image(contenu: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(contenu))
    image.load()
    return image


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


async def _deposer(
    client: AsyncClient, compte: Compte, contenu: bytes, nom: str = "logo.png", **extra: str
) -> Response:
    return await client.put(
        "/entreprise/logo",
        files={"fichier": (nom, contenu, "image/png")},
        data=extra,
        headers=compte.auth,
    )


def _objet_s3(cle: str) -> bytes:
    return storage.get_s3_client().get_object(Bucket=storage.nom_bucket(), Key=cle)["Body"].read()


def _cles_s3(entreprise_id: UUID) -> set[str]:
    reponse = storage.get_s3_client().list_objects_v2(
        Bucket=storage.nom_bucket(), Prefix=prefixe_logo(entreprise_id)
    )
    return {o["Key"] for o in reponse.get("Contents", []) if "Key" in o}


def _purger_s3(entreprise_ids: list[str]) -> None:
    client = storage.get_s3_client()
    for entreprise_id in entreprise_ids:
        for cle in _cles_s3(UUID(entreprise_id)):
            client.delete_object(Bucket=storage.nom_bucket(), Key=cle)


@pytest.fixture
def comptes(registre: RegistreComptes) -> Iterator[RegistreComptes]:
    """Le registre de comptes, plus la purge des objets S3 de leurs entreprises."""
    try:
        yield registre
    finally:
        _purger_s3(registre.entreprises)


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, comptes: RegistreComptes
) -> AsyncIterator[Compte]:
    yield await _compte_verifie(client, outbox, comptes)


async def _logo_url(client: AsyncClient, compte: Compte) -> str | None:
    me = await client.get("/me", headers=compte.auth)
    assert me.status_code == 200
    valeur = me.json()["entreprise"]["logo_url"]
    assert valeur is None or isinstance(valeur, str)
    return valeur


# ---------------------------------------------------------------------------
# Normalisation (sans réseau)
# ---------------------------------------------------------------------------


def test_normalisation_png_reduit_et_retire_les_donnees_cachees() -> None:
    logo = normaliser_logo(_png())
    image = _image(logo.contenu)
    assert (logo.extension, logo.type_mime, image.format) == ("png", "image/png", "PNG")
    assert image.size == (1200, 300)  # proportions gardées, plus grand côté à 1200 px
    assert SECRET not in logo.contenu
    assert "Comment" not in image.info
    assert "icc_profile" not in image.info


def test_normalisation_jpeg_applique_l_orientation_et_retire_l_exif() -> None:
    logo = normaliser_logo(_jpeg_gps())
    image = _image(logo.contenu)
    assert (logo.extension, image.format) == ("jpg", "JPEG")
    assert image.size == (750, 1200)  # tourné de 90° (orientation 6), puis réduit
    assert len(image.getexif()) == 0
    assert SECRET not in logo.contenu


def test_normalisation_garde_la_transparence_d_un_png_a_palette() -> None:
    source = Image.new("P", (40, 20))
    source.putpalette([255, 255, 255, 23, 36, 58])
    source.info["transparency"] = 0
    sortie = io.BytesIO()
    source.save(sortie, "PNG")
    image = _image(normaliser_logo(sortie.getvalue()).contenu)
    assert (image.mode, image.info.get("transparency")) == ("P", 0)


# ---------------------------------------------------------------------------
# API sur MinIO
# ---------------------------------------------------------------------------


async def test_png_depose_relu_et_stocke_sous_le_dossier_de_l_entreprise(
    client: AsyncClient, compte: Compte
) -> None:
    resp = await _deposer(client, compte, _png())
    assert resp.status_code == 200, resp.text
    cle = resp.json()["logo_url"]
    assert cle.startswith(f"medias/{compte.entreprise_id}/logo/") and cle.endswith(".png")
    assert await _logo_url(client, compte) == cle

    lu = await client.get("/entreprise/logo", headers=compte.auth)
    assert lu.status_code == 200
    assert lu.headers["content-type"] == "image/png"
    assert lu.headers["x-content-type-options"] == "nosniff"
    assert "private" in lu.headers["cache-control"]
    assert lu.content == _objet_s3(cle)  # l'API sert l'objet stocké, déjà nettoyé
    assert SECRET not in lu.content
    assert _image(lu.content).size == (1200, 300)


async def test_jpeg_accepte_sans_exif_ni_gps(client: AsyncClient, compte: Compte) -> None:
    resp = await _deposer(client, compte, _jpeg_gps(), nom="photo.jpg")
    assert resp.status_code == 200, resp.text
    assert resp.json()["logo_url"].endswith(".jpg")
    lu = await client.get("/entreprise/logo", headers=compte.auth)
    assert lu.headers["content-type"] == "image/jpeg"
    assert len(_image(lu.content).getexif()) == 0
    assert SECRET not in lu.content


@pytest.mark.parametrize(
    ("contenu", "nom", "code", "message"),
    [
        (
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "logo.png",  # nom et type annoncés mensongers : seul le contenu compte
            415,
            "PNG ou JPG uniquement",
        ),
        (b"GIF89a" + b"\0" * 64, "logo.gif", 415, "PNG ou JPG uniquement"),
        (b"\x89PNG\r\n\x1a\n" + b"\0" * TAILLE_MAX_OCTETS, "lourd.png", 413, "2 Mo maximum"),
        (_bombe(), "bombe.png", 422, "trop grande"),
        (_png()[:120], "tronque.png", 422, "illisible"),
        (b"", "vide.png", 415, "PNG ou JPG uniquement"),
    ],
    ids=["svg-deguise", "gif", "trop-lourd", "bombe", "tronque", "vide"],
)
async def test_fichier_refuse_sans_rien_stocker(
    client: AsyncClient, compte: Compte, contenu: bytes, nom: str, code: int, message: str
) -> None:
    resp = await _deposer(client, compte, contenu, nom=nom)
    assert resp.status_code == code, resp.text
    assert message in resp.json()["detail"]
    assert await _logo_url(client, compte) is None
    assert _cles_s3(compte.entreprise_id) == set()


async def test_remplacer_garde_l_ancien_objet_et_retirer_efface_la_reference(
    client: AsyncClient, compte: Compte
) -> None:
    premiere = (await _deposer(client, compte, _png())).json()["logo_url"]
    seconde = (await _deposer(client, compte, _jpeg_gps(), nom="b.jpg")).json()["logo_url"]
    assert seconde != premiere
    assert await _logo_url(client, compte) == seconde
    lu = await client.get("/entreprise/logo", headers=compte.auth)
    assert lu.headers["content-type"] == "image/jpeg"
    # L'ancien objet reste : un devis validé peut en avoir figé la clé (RG_05).
    assert _cles_s3(compte.entreprise_id) == {premiere, seconde}

    retire = await client.delete("/entreprise/logo", headers=compte.auth)
    assert retire.status_code == 200
    assert retire.json()["logo_url"] is None
    assert await _logo_url(client, compte) is None
    assert (await client.get("/entreprise/logo", headers=compte.auth)).status_code == 404
    assert _cles_s3(compte.entreprise_id) == {premiere, seconde}


async def test_patch_entreprise_refuse_toujours_logo_url(
    client: AsyncClient, compte: Compte
) -> None:
    resp = await client.patch(
        "/entreprise", json={"logo_url": "http://169.254.169.254/latest"}, headers=compte.auth
    )
    assert resp.status_code == 422
    assert await _logo_url(client, compte) is None


async def test_logo_reserve_au_proprietaire_mais_lisible_par_l_equipe(
    client: AsyncClient, compte: Compte
) -> None:
    assert (await _deposer(client, compte, _png())).status_code == 200
    await _sql_backoffice(
        "UPDATE utilisateur SET role = 'COLLABORATEUR' WHERE id = :u", u=compte.utilisateur_id
    )
    jeton = (await _login(client, compte.email)).json()["access_token"]
    collaborateur = Compte(**{**vars(compte), "access_token": jeton})
    assert (await _deposer(client, collaborateur, _png((10, 10)))).status_code == 403
    assert (await client.delete("/entreprise/logo", headers=collaborateur.auth)).status_code == 403
    assert (await client.get("/entreprise/logo", headers=collaborateur.auth)).status_code == 200
    assert len(_cles_s3(compte.entreprise_id)) == 1


async def test_sans_jeton_401(client: AsyncClient) -> None:
    assert (await client.get("/entreprise/logo")).status_code == 401
    assert (await client.delete("/entreprise/logo")).status_code == 401
    resp = await client.put("/entreprise/logo", files={"fichier": ("a.png", _png(), "image/png")})
    assert resp.status_code == 401


async def test_stockage_indisponible_503_sans_modifier_le_profil(
    client: AsyncClient, compte: Compte, monkeypatch: pytest.MonkeyPatch
) -> None:
    autre = get_settings().model_copy(update={"S3_BUCKET_NAME": "rudder-bucket-inexistant"})
    monkeypatch.setattr(storage, "get_settings", lambda: autre)
    resp = await _deposer(client, compte, _png())
    assert resp.status_code == 503
    assert "indisponible" in resp.json()["detail"]
    assert await _logo_url(client, compte) is None


# ---------------------------------------------------------------------------
# Isolation entre deux entreprises (RG_06)
# ---------------------------------------------------------------------------


async def test_isolation_a_b(
    client: AsyncClient, outbox: OutboxEmailSender, comptes: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, comptes)
    b = await _compte_verifie(client, outbox, comptes)
    cle_a = (await _deposer(client, a, _png())).json()["logo_url"]

    # B n'a pas de logo : il ne voit jamais celui de A.
    assert (await client.get("/entreprise/logo", headers=b.auth)).status_code == 404

    # Une clé ou un dossier fournis par B sont ignorés : la clé dérive du jeton.
    resp = await _deposer(client, b, _jpeg_gps(), nom="b.jpg", logo_url=cle_a, cle=cle_a)
    assert resp.status_code == 200
    cle_b = resp.json()["logo_url"]
    assert cle_b.startswith(f"medias/{b.entreprise_id}/logo/")
    assert _cles_s3(a.entreprise_id) == {cle_a}
    assert _cles_s3(b.entreprise_id) == {cle_b}

    lu_a = await client.get("/entreprise/logo", headers=a.auth)
    lu_b = await client.get("/entreprise/logo", headers=b.auth)
    assert (lu_a.headers["content-type"], lu_b.headers["content-type"]) == (
        "image/png",
        "image/jpeg",
    )

    # B retire son logo : celui de A est intact.
    assert (await client.delete("/entreprise/logo", headers=b.auth)).status_code == 200
    assert await _logo_url(client, a) == cle_a


async def test_contrat_logo_entreprise_refuse_une_cle_d_une_autre_entreprise(
    client: AsyncClient, outbox: OutboxEmailSender, comptes: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, comptes)
    b = await _compte_verifie(client, outbox, comptes)
    cle_a = (await _deposer(client, a, _png())).json()["logo_url"]

    async with tenant_transaction(a.entreprise_id, a.utilisateur_id) as s:
        logo = await contrat.logo_entreprise(s, cle_a)
    assert logo.type_mime == "image/png"
    assert logo.contenu == _objet_s3(cle_a)

    remontee = f"medias/{b.entreprise_id}/logo/../../{a.entreprise_id}/logo/{cle_a[-40:]}"
    for cle in (cle_a, remontee, f"{prefixe_logo(b.entreprise_id)}x.png", "pdfs/x.png"):
        with pytest.raises(ValueError, match="étrangère"):
            async with tenant_transaction(b.entreprise_id, b.utilisateur_id) as s:
                await contrat.logo_entreprise(s, cle)
