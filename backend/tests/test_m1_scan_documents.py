"""Scans IA d'attestation décennale (E04) et de RIB (E05) : validation, mod 97, RG_01."""

import io

from httpx import AsyncClient
from PIL import Image

from app.modules.m2_ia.documents import verifier_iban_mod97
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.test_m1_auth import _compte_verifie


def _png_valide() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(240, 240, 240)).save(buf, "PNG")
    return buf.getvalue()


def test_verifier_iban_mod97() -> None:
    assert verifier_iban_mod97("FR76 3000 6000 0112 3456 7890 189") is True
    assert verifier_iban_mod97("FR7630006000011234567890188") is False
    assert verifier_iban_mod97("INVALIDE") is False


async def test_scan_attestation_et_rib_ne_modifient_pas_l_entreprise(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_verifie(client, outbox, registre)
    png = _png_valide()

    # Format refusé (SVG / texte).
    r_svg = await client.post(
        "/entreprise/scan-attestation",
        headers=a.auth,
        files={"fichier": ("att.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert r_svg.status_code == 422

    # Scan attestation PNG valide : retourne une proposition sans modifier l'entreprise (RG_01).
    r_att = await client.post(
        "/entreprise/scan-attestation",
        headers=a.auth,
        files={"fichier": ("attestation.png", png, "image/png")},
    )
    assert r_att.status_code == 200, r_att.text
    att = r_att.json()
    assert att["decennale_assureur"]
    assert att["decennale_numero"]
    assert att["decennale_date_validite"] == "2027-12-31"

    # Scan RIB PNG valide : IBAN vérifié mod 97.
    r_rib = await client.post(
        "/entreprise/scan-rib",
        headers=a.auth,
        files={"fichier": ("rib.png", png, "image/png")},
    )
    assert r_rib.status_code == 200, r_rib.text
    rib = r_rib.json()
    assert rib["iban_rib"] == "FR7630006000011234567890189"
    assert rib["iban_valide"] is True

    # RG_01 : aucune écriture automatique dans l'entreprise.
    me = (await client.get("/me", headers=a.auth)).json()
    assert me["entreprise"]["decennale_assureur"] is None
    assert me["entreprise"]["iban_rib"] is None

    # Sans session : 401.
    assert (
        await client.post(
            "/entreprise/scan-rib",
            files={"fichier": ("rib.png", png, "image/png")},
        )
    ).status_code == 401
