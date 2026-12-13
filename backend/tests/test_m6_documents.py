"""m6_documents : PDF figé (US-29), envoi et lien public (US-32), mentions RG_07 et US-44.

Sur PostgreSQL et MinIO réels : PDF généré à la validation et relu tel quel, mentions B2C /
B2B / franchise, logo figé (RG_05), rattrapage quand le stockage tombe, aperçu E12, envoi par
email (pièce jointe, lien, RGPD), échec SMTP tracé, lien public (empreinte seule, expiration,
révocation), canaux « lien » et « manuel », renvoi, refus, isolation A/B (RG_06).
"""

import hashlib
import hmac
import io
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import asyncpg
import pytest
from httpx import AsyncClient
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import CursorResult, text
from sqlalchemy.exc import DBAPIError

from app.core import storage
from app.core.config import get_settings
from app.core.database import tenant_transaction
from app.core.mail import OutgoingEmail, get_email_sender
from app.main import app
from app.modules.m5_devis import contrat as m5
from app.modules.m6_documents.rendu import RenduImpossible, euros, nombre, rendre_pdf, taux
from app.modules.m6_documents.service import expiration_lien
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte
from tests.test_m5_devis import MEDIATEUR, _client, _compte_pret, _devis, _ok

LIBRE = {"designation": "Dépose ancienne baignoire", "type_ligne": "FORFAIT", "unite": "FORFAIT"}
PENALITES = "Taux d'intérêt légal majoré de 10 points"


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


async def _valide(
    client: AsyncClient, compte: Compte, client_id: str, prix: str = "100.00"
) -> dict[str, Any]:
    d = await _devis(
        client, compte, client_id=client_id, lignes=[{**LIBRE, "prix_unitaire_ht": prix}]
    )
    return await _ok(await client.post(f"/devis/{d['id']}/valider", headers=compte.auth))


async def _sql(compte: Compte, sql: str, **params: object) -> Any:
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        resultat = await s.execute(text(sql), params)
        # UPDATE sans RETURNING : CursorResult sans lignes à lire.
        renvoie = isinstance(resultat, CursorResult) and resultat.returns_rows
        return resultat.mappings().all() if renvoie else []


async def _pdf_url(compte: Compte, devis_id: str) -> str | None:
    lignes = await _sql(compte, "SELECT pdf_url FROM devis WHERE id = :id", id=devis_id)
    valeur: str | None = lignes[0]["pdf_url"]
    return valeur


def _objet(cle: str) -> bytes:
    return storage.get_s3_client().get_object(Bucket=storage.nom_bucket(), Key=cle)["Body"].read()


def _texte_pdf(pdf: bytes) -> str:
    """Texte extrait, espaces insécables normalisés pour les comparaisons."""
    texte = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages)
    return " ".join(texte.replace(" ", " ").replace(" ", " ").split())


def _chemin_public(lien: str) -> str:
    """Le lien ouvre la page de la PWA (lecture, signature, refus) ; l'API sert le PDF sous le
    même chemin, sur sa propre adresse (DEC-076)."""
    base = get_settings().FRONTEND_URL
    assert base and lien.startswith(base.rstrip("/"))
    return lien.removeprefix(base.rstrip("/"))


def _empreinte(jeton: str) -> str:
    pepper = get_settings().PUBLIC_LINK_TOKEN_PEPPER
    assert pepper is not None
    return hmac.new(pepper.get_secret_value().encode(), jeton.encode(), hashlib.sha256).hexdigest()


async def _envoyer(client: AsyncClient, compte: Compte, devis_id: str, **corps: object) -> Any:
    return await client.post(f"/devis/{devis_id}/envoyer", json=corps, headers=compte.auth)


class _RelaisEnPanne:
    async def send(self, email: OutgoingEmail) -> None:
        raise ConnectionRefusedError("relais SMTP injoignable")


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_pret(client, outbox, registre)


# ---------------------------------------------------------------------------
# Migration 0006 : consulter_lien_partage utilisable (DEC-036)
# ---------------------------------------------------------------------------

_ETAT_0006 = """
SELECT
  pg_get_functiondef('consulter_lien_partage(char)'::regprocedure) AS fonction,
  (SELECT proacl::text FROM pg_proc
    WHERE oid = 'consulter_lien_partage(char)'::regprocedure) AS droits,
  (SELECT prosecdef FROM pg_proc
    WHERE oid = 'consulter_lien_partage(char)'::regprocedure) AS security_definer
"""


async def _etat_0006(url_owner: str) -> asyncpg.Record:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        etat = await conn.fetchrow(_ETAT_0006)
        # Appel réel avec une empreinte inconnue : aucune ligne, ou l'erreur d'ambiguïté.
        try:
            await conn.fetch("SELECT * FROM consulter_lien_partage(repeat('0', 64))")
            appel = "ok"
        except asyncpg.PostgresError as exc:
            appel = type(exc).__name__
    finally:
        await conn.close()
    assert etat is not None
    return {**dict(etat), "appel": appel}


async def test_migration_0006_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0005")
    avant = await _etat_0006(base_jetable)
    assert avant["appel"] == "AmbiguousColumnError"  # le défaut du MPD

    await alembic(base_jetable, "upgrade", "0006")
    apres = await _etat_0006(base_jetable)
    assert apres["appel"] == "ok"
    assert "AND lien_partage_devis.expire_le > now()" in apres["fonction"]
    # Mêmes garanties : SECURITY DEFINER, EXECUTE à auth_user seulement, une ligne change.
    assert apres["security_definer"] is True
    assert apres["droits"] == avant["droits"]
    assert apres["fonction"].count("\n") == avant["fonction"].count("\n")

    await alembic(base_jetable, "downgrade", "0005")
    retour = await _etat_0006(base_jetable)
    assert retour["fonction"] == avant["fonction"], "doit revenir à la version du MPD"


# ---------------------------------------------------------------------------
# Formats (sans réseau) et anti-SSRF
# ---------------------------------------------------------------------------


def test_formats_francais_en_decimal() -> None:
    assert euros(Decimal("1234.5")) == "1 234,50 €"
    assert euros(Decimal("0.005")) == "0,01 €"  # ROUND_HALF_UP au centime (RG_03)
    assert euros(1500) == "1 500,00 €"
    assert nombre(Decimal("2.750")) == "2,75"
    assert nombre(Decimal("10.00")) == "10"
    assert taux(Decimal("5.50")) == "5,5 %"
    with pytest.raises(TypeError):
        euros(12.5)  # jamais de flottant


@pytest.mark.parametrize(
    "ressource",
    [
        '<img src="http://169.254.169.254/latest/meta-data">',
        '<img src="file:///etc/passwd">',
        '<link rel="stylesheet" href="https://exemple.fr/x.css">',
        "<style>@import url('http://127.0.0.1:9000/');</style>",
    ],
)
def test_rendu_refuse_toute_ressource_externe(ressource: str) -> None:
    with pytest.raises(RenduImpossible):
        rendre_pdf(f"<html><body>{ressource}<p>Devis</p></body></html>")


# ---------------------------------------------------------------------------
# PDF figé (US-29, RG_07)
# ---------------------------------------------------------------------------


async def test_validation_genere_un_pdf_fige_conforme_b2c(
    client: AsyncClient, compte: Compte
) -> None:
    c = await _client(client, compte, nom_ou_raison_sociale="DUPONT <b>Jean</b>")
    d = await _valide(client, compte, c["id"])
    cle = await _pdf_url(compte, d["id"])
    assert cle == f"pdfs/{compte.entreprise_id}/{d['id']}.pdf"

    resp = await client.get(f"/devis/{d['id']}/pdf", headers=compte.auth)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert f'filename="Devis-{d["numero"]}.pdf"' in resp.headers["content-disposition"]
    assert resp.content == _objet(cle)  # relu tel quel, jamais régénéré

    texte = _texte_pdf(resp.content)
    for attendu in (
        d["numero"],
        "DUPONT <b>Jean</b>",  # échappé : affiché tel quel, jamais interprété
        "Dépose ancienne baignoire",
        "Total HT 100,00 €",
        "TVA 20 % (sur 100,00 €) 20,00 €",
        "Net à payer TTC 120,00 €",
        "vous disposez d’un délai de 14 jours pour vous rétracter "
        "(art. L221-18 du Code de la consommation)",
        MEDIATEUR,
        "Données personnelles",
        "Bon pour accord",
    ):
        assert attendu in texte, attendu
    assert "Pénalités de retard" not in texte


async def test_pdf_b2b_et_franchise(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(
        client,
        outbox,
        registre,
        regime_tva="FRANCHISE_BASE",
        taux_tva_defaut="0",
        numero_tva_intracom=None,
        penalites_retard_defaut=PENALITES,
        forme_juridique="SAS",
        capital_social="7500.50",
    )
    pro = await _client(
        client, compte, nom_ou_raison_sociale="SCI Les Lilas", type_client="PRO",
        siret="73282932000074",
    )  # fmt: skip
    d = await _valide(client, compte, pro["id"])
    texte = _texte_pdf((await client.get(f"/devis/{d['id']}/pdf", headers=compte.auth)).content)
    assert "TVA non applicable, art. 293 B du CGI" in texte
    assert "SAS au capital de 7 500,50 €" in texte  # snapshot relu en Decimal, jamais en float
    assert "Net à payer TTC 100,00 €" in texte
    assert f"Pénalités de retard : {PENALITES}" in texte
    assert "40 €" in texte and "D441-5" in texte
    assert "rétractation" not in texte and MEDIATEUR not in texte


async def test_pdf_reprend_les_conditions_propres_au_devis(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """DEC-045 : la valeur du devis l'emporte sur celle du profil ; sans valeur propre, celle du
    profil ; une fois figé, le PDF ne suit plus le profil."""
    compte = await _compte_pret(
        client,
        outbox,
        registre,
        penalites_retard_defaut=PENALITES,
        mention_dechets_defaut="Déchets du profil",
    )
    pro = await _client(
        client, compte, nom_ou_raison_sociale="SCI Les Lilas", type_client="PRO",
        siret="73282932000074",
    )  # fmt: skip
    d = await _devis(
        client, compte, client_id=pro["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "100.00"}]
    )
    propres = {
        "duree_validite_jours": 45,
        "delai_intervention": "Début des travaux sous 3 semaines",
        "conditions_paiement": "Paiement à 15 jours",
        "penalites_retard": "Taux d'intérêt légal majoré de 5 points",
    }
    await _ok(await client.patch(f"/devis/{d['id']}", json=propres, headers=compte.auth))
    d = await _ok(await client.post(f"/devis/{d['id']}/valider", headers=compte.auth))
    await _ok(
        await client.patch(
            "/entreprise", json={"mention_dechets_defaut": "Changé après"}, headers=compte.auth
        )
    )

    texte = _texte_pdf((await client.get(f"/devis/{d['id']}/pdf", headers=compte.auth)).content)
    assert "devis valable 45 jours" in texte
    assert "Intervention : Début des travaux sous 3 semaines" in texte
    assert "Conditions de paiement : Paiement à 15 jours" in texte
    assert "Pénalités de retard : Taux d'intérêt légal majoré de 5 points" in texte
    assert "Gestion des déchets : Déchets du profil" in texte  # valeur du profil, figée
    assert PENALITES not in texte and "Changé après" not in texte
    assert "30 % à la commande" not in texte  # conditions du profil remplacées


async def test_le_pdf_garde_le_logo_fige_a_la_validation(
    client: AsyncClient, compte: Compte
) -> None:
    def png(couleur: tuple[int, int, int]) -> bytes:
        sortie = io.BytesIO()
        Image.new("RGB", (60, 30), couleur).save(sortie, "PNG")
        return sortie.getvalue()

    fichier = {"fichier": ("logo.png", png((31, 138, 114)), "image/png")}
    await _ok(await client.put("/entreprise/logo", files=fichier, headers=compte.auth))
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    autre = {"fichier": ("autre.png", png((220, 38, 38)), "image/png")}
    await _ok(await client.put("/entreprise/logo", files=autre, headers=compte.auth))

    pdf = (await client.get(f"/devis/{d['id']}/pdf", headers=compte.auth)).content
    images = [img for page in PdfReader(io.BytesIO(pdf)).pages for img in page.images]
    assert len(images) == 1
    assert images[0].image is not None
    assert images[0].image.convert("RGB").getpixel((5, 5)) == (31, 138, 114)  # l'ancien logo


async def test_stockage_en_panne_la_validation_passe_et_le_pdf_suit(
    client: AsyncClient, compte: Compte, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = await _client(client, compte)
    panne = get_settings().model_copy(update={"S3_BUCKET_NAME": "rudder-bucket-inexistant"})
    monkeypatch.setattr(storage, "get_settings", lambda: panne)
    d = await _valide(client, compte, c["id"])
    assert d["statut"] == "VALIDE" and d["numero"]  # numéro obtenu malgré la panne
    assert await _pdf_url(compte, d["id"]) is None
    assert (await client.get(f"/devis/{d['id']}/pdf", headers=compte.auth)).status_code == 503

    monkeypatch.undo()
    resp = await client.get(f"/devis/{d['id']}/pdf", headers=compte.auth)
    assert resp.status_code == 200
    assert await _pdf_url(compte, d["id"]) == f"pdfs/{compte.entreprise_id}/{d['id']}.pdf"


async def test_contrat_m5_pdf_pose_une_fois_et_expiration_du_lien(
    client: AsyncClient, compte: Compte
) -> None:
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    brouillon = await _devis(client, compte, client_id=c["id"], lignes=[LIBRE])
    cle = await _pdf_url(compte, d["id"])
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        # Clé déjà posée : jamais remplacée ; brouillon : jamais de PDF.
        assert not await m5.enregistrer_pdf(s, UUID(d["id"]), "pdfs/autre.pdf")
        assert not await m5.enregistrer_pdf(s, UUID(brouillon["id"]), "pdfs/autre.pdf")
        fige = await m5.devis_fige(s, UUID(d["id"]))
    assert fige is not None and await _pdf_url(compte, d["id"]) == cle
    assert await _pdf_url(compte, brouillon["id"]) is None

    # Fin de validité (23:59:59 à Paris) + 30 jours ; au moins 7 jours pour un renvoi tardif.
    paris = ZoneInfo("Europe/Paris")
    validite = date.fromisoformat(d["date_validite"])
    maintenant = datetime.now(UTC)
    attendu = datetime.combine(validite, time.max, tzinfo=paris) + timedelta(days=30)
    assert expiration_lien(fige, maintenant) == attendu
    tardif = attendu + timedelta(days=100)
    assert expiration_lien(fige, tardif) == tardif + timedelta(days=7)


async def test_brouillon_sans_pdf_ni_apercu(client: AsyncClient, compte: Compte) -> None:
    c = await _client(client, compte)
    brouillon = await _devis(client, compte, client_id=c["id"])
    for route in ("pdf", "apercu"):
        resp = await client.get(f"/devis/{brouillon['id']}/{route}", headers=compte.auth)
        assert resp.status_code == 404, route
    assert (await _envoyer(client, compte, brouillon["id"], canal="MANUEL")).status_code == 404


async def test_apercu_html_isole(client: AsyncClient, compte: Compte) -> None:
    c = await _client(client, compte, nom_ou_raison_sociale="<script>alert(1)</script>")
    d = await _valide(client, compte, c["id"])
    resp = await client.get(f"/devis/{d['id']}/apercu", headers=compte.auth)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in resp.headers["content-security-policy"]
    assert d["numero"] in resp.text
    assert "<script>alert" not in resp.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in resp.text
    assert "http://" not in resp.text and "https://" not in resp.text


# ---------------------------------------------------------------------------
# Envoi et lien public (US-32, US-44)
# ---------------------------------------------------------------------------


async def test_envoi_par_email_puis_lien_public(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender
) -> None:
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    resp = await _envoyer(
        client, compte, d["id"], canal="EMAIL", destinataire="jean.dupont@exemple.fr",
        objet="Votre devis salle de bain", message="Bonjour,\n\nVoici <b>le devis</b>.",
    )  # fmt: skip
    envoi = await _ok(resp)
    assert envoi["statut_devis"] == "ENVOYE" and envoi["canal"] == "EMAIL"

    email = outbox.sent[-1]
    assert email.to == "jean.dupont@exemple.fr"
    assert email.subject == "Votre devis salle de bain"
    assert email.reply_to == _profil_email()
    assert envoi["lien"] in email.text and envoi["lien"] in email.html
    assert "&lt;b&gt;le devis&lt;/b&gt;" in email.html  # message de l'artisan échappé
    for corps in (email.text, email.html):
        assert "Information sur vos données personnelles" in corps  # US-44
    (piece,) = email.pieces_jointes
    cle = await _pdf_url(compte, d["id"])
    assert cle is not None
    assert (piece.nom, piece.type_mime) == (f"Devis-{d['numero']}.pdf", "application/pdf")
    assert piece.contenu == _objet(cle)

    lu = await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth))
    assert lu["statut"] == "ENVOYE" and lu["envoye_le"] is not None
    traces = await _sql(
        compte, "SELECT canal, destinataire, statut_envoi FROM envoi_devis WHERE devis_id = :d",
        d=d["id"],
    )  # fmt: skip
    assert [dict(t) for t in traces] == [
        {"canal": "EMAIL", "destinataire": "jean.dupont@exemple.fr", "statut_envoi": "ENVOYE"}
    ]

    # Lien public : sans session, PDF figé, ni cache ni indexation.
    chemin = _chemin_public(envoi["lien"])
    jeton = chemin.rsplit("/", 1)[1]
    public = await client.get(chemin)
    assert public.status_code == 200
    assert public.content == _objet(cle)
    assert public.headers["cache-control"] == "no-store"
    assert "noindex" in public.headers["x-robots-tag"]
    liens = await _sql(
        compte, "SELECT token_hash, nb_consultations FROM lien_partage_devis WHERE devis_id = :d",
        d=d["id"],
    )  # fmt: skip
    assert len(liens) == 1
    assert liens[0]["token_hash"] == _empreinte(jeton)  # empreinte seule, jamais le jeton
    assert liens[0]["token_hash"] != hashlib.sha256(jeton.encode()).hexdigest()
    assert liens[0]["nb_consultations"] == 1


def _profil_email() -> str:
    from tests.test_m1_auth import _profil_complet

    email = _profil_complet()["email_contact"]
    assert isinstance(email, str)
    return email


async def test_lien_public_inconnu_expire_ou_revoque(client: AsyncClient, compte: Compte) -> None:
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    chemin = _chemin_public(
        (await _ok(await _envoyer(client, compte, d["id"], canal="LIEN_PARTAGE")))["lien"]
    )
    assert (await client.get(chemin)).status_code == 200

    for inconnu in ("/public/devis/" + "A" * 43, "/public/devis/court", "/public/devis/%2e%2e"):
        assert (await client.get(inconnu)).status_code == 404, inconnu

    await _sql(
        compte,
        "UPDATE lien_partage_devis SET created_at = now() - interval '2 days', "
        "expire_le = now() - interval '1 day' WHERE devis_id = :d",
        d=d["id"],
    )
    assert (await client.get(chemin)).status_code == 404

    autre = _chemin_public(
        (await _ok(await _envoyer(client, compte, d["id"], canal="LIEN_PARTAGE")))["lien"]
    )
    assert (await client.get(autre)).status_code == 200
    await _sql(
        compte, "UPDATE lien_partage_devis SET revoque_le = now() WHERE devis_id = :d", d=d["id"]
    )
    assert (await client.get(autre)).status_code == 404


async def test_echec_smtp_trace_sans_envoyer_le_devis(client: AsyncClient, compte: Compte) -> None:
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    app.dependency_overrides[get_email_sender] = lambda: _RelaisEnPanne()
    try:
        resp = await _envoyer(
            client, compte, d["id"], canal="EMAIL", destinataire="jean.dupont@exemple.fr"
        )
    finally:
        app.dependency_overrides.pop(get_email_sender, None)
    assert resp.status_code == 502
    assert "n'est pas parti" in resp.json()["detail"]
    assert (await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth)))[
        "statut"
    ] == "VALIDE"
    traces = await _sql(
        compte,
        "SELECT statut_envoi, erreur_detail FROM envoi_devis WHERE devis_id = :d", d=d["id"],
    )  # fmt: skip
    assert [dict(t) for t in traces] == [
        {"statut_envoi": "ECHEC", "erreur_detail": "ConnectionRefusedError"}
    ]
    liens = await _sql(
        compte, "SELECT revoque_le FROM lien_partage_devis WHERE devis_id = :d", d=d["id"]
    )
    assert liens[0]["revoque_le"] is not None  # le lien jamais reçu ne sert à personne


@pytest.mark.parametrize("canal", ["LIEN_PARTAGE", "MANUEL"])
async def test_lien_copie_ou_pdf_partage_comptent_comme_envoi(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender, canal: str
) -> None:
    c = await _client(client, compte, nom_ou_raison_sociale="MARTIN Paul")
    d = await _valide(client, compte, c["id"])
    avant = len(outbox.sent)
    envoi = await _ok(await _envoyer(client, compte, d["id"], canal=canal))
    assert (envoi["canal"], envoi["destinataire"], envoi["statut_devis"]) == (
        canal,
        "MARTIN Paul",
        "ENVOYE",
    )
    assert len(outbox.sent) == avant  # aucun email : l'artisan transmet lui-même
    assert (await client.get(_chemin_public(envoi["lien"]))).status_code == 200


async def test_renvoi_garde_le_meme_pdf_et_le_pdf_est_fige(
    client: AsyncClient, compte: Compte
) -> None:
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    await _ok(await _envoyer(client, compte, d["id"], canal="MANUEL"))
    cle = await _pdf_url(compte, d["id"])
    await _ok(await _envoyer(client, compte, d["id"], canal="EMAIL", destinataire="a@exemple.fr"))
    assert await _pdf_url(compte, d["id"]) == cle
    traces = await _sql(compte, "SELECT canal FROM envoi_devis WHERE devis_id = :d", d=d["id"])
    assert sorted(t["canal"] for t in traces) == ["EMAIL", "MANUEL"]

    with pytest.raises(DBAPIError, match="figés après envoi"):  # trg_devis_garde (RG_05)
        await _sql(compte, "UPDATE devis SET pdf_url = 'pdfs/autre.pdf' WHERE id = :d", d=d["id"])


async def test_envoi_prerempli_pour_e13(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender
) -> None:
    c = await _client(client, compte, email="jean.dupont@exemple.fr")
    d = await _valide(client, compte, c["id"])
    prerempli = await _ok(await client.get(f"/devis/{d['id']}/envoi", headers=compte.auth))
    assert prerempli["destinataire"] == "jean.dupont@exemple.fr"
    assert prerempli["nom_fichier"] == f"Devis-{d['numero']}.pdf"
    assert d["numero"] in prerempli["message"] and prerempli["envoyable"] is True
    assert prerempli["objet"].startswith("Votre devis")

    # Sans saisie, l'email envoyé reprend exactement ces valeurs.
    await _ok(await _envoyer(client, compte, d["id"], canal="EMAIL", destinataire="a@exemple.fr"))
    assert outbox.sent[-1].subject == prerempli["objet"]
    assert prerempli["message"].split("\n\n")[1] in outbox.sent[-1].text
    traces = await _sql(compte, "SELECT id FROM envoi_devis WHERE devis_id = :d", d=d["id"])
    assert len(traces) == 1  # lire le prérempli n'envoie ni ne trace rien

    sans_email = await _valide(client, compte, (await _client(client, compte))["id"])
    lu = await _ok(await client.get(f"/devis/{sans_email['id']}/envoi", headers=compte.auth))
    assert lu["destinataire"] is None
    await _ok(await client.post(f"/devis/{sans_email['id']}/archiver", headers=compte.auth))
    lu = await _ok(await client.get(f"/devis/{sans_email['id']}/envoi", headers=compte.auth))
    assert lu["envoyable"] is False

    brouillon = await _devis(client, compte, client_id=c["id"], lignes=[LIBRE])
    resp = await client.get(f"/devis/{brouillon['id']}/envoi", headers=compte.auth)
    assert resp.status_code == 404


async def test_envois_refuses(client: AsyncClient, compte: Compte) -> None:
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    sans_adresse = await _envoyer(client, compte, d["id"], canal="EMAIL")
    assert sans_adresse.status_code == 422
    mauvaise = await _envoyer(client, compte, d["id"], canal="EMAIL", destinataire="pas-un-email")
    assert mauvaise.status_code == 422
    assert (await _envoyer(client, compte, d["id"], canal="FAX")).status_code == 422

    await _ok(await _envoyer(client, compte, d["id"], canal="MANUEL"))
    await _ok(await client.post(f"/devis/{d['id']}/accepter", headers=compte.auth))
    accepte = await _envoyer(client, compte, d["id"], canal="MANUEL")
    assert accepte.status_code == 409

    archive = await _valide(client, compte, c["id"])
    await _ok(await client.post(f"/devis/{archive['id']}/archiver", headers=compte.auth))
    assert (await _envoyer(client, compte, archive["id"], canal="MANUEL")).status_code == 409


async def test_sans_jeton_401(client: AsyncClient) -> None:
    devis_id = uuid4()
    assert (await client.get(f"/devis/{devis_id}/pdf")).status_code == 401
    assert (await client.get(f"/devis/{devis_id}/apercu")).status_code == 401
    assert (await client.get(f"/devis/{devis_id}/envoi")).status_code == 401
    resp = await client.post(f"/devis/{devis_id}/envoyer", json={"canal": "MANUEL"})
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Isolation entre deux entreprises (RG_06)
# ---------------------------------------------------------------------------


async def test_isolation_a_b(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_pret(client, outbox, registre)
    b = await _compte_pret(client, outbox, registre)
    d = await _valide(client, a, (await _client(client, a))["id"])
    await _ok(await _envoyer(client, a, d["id"], canal="LIEN_PARTAGE"))

    for route in ("pdf", "apercu", "envoi"):
        assert (await client.get(f"/devis/{d['id']}/{route}", headers=b.auth)).status_code == 404
    assert (await _envoyer(client, b, d["id"], canal="MANUEL")).status_code == 404

    # B ne voit ni les liens ni les envois de A, et ne peut pas en créer sur son devis.
    for table in ("lien_partage_devis", "envoi_devis"):
        assert await _sql(b, f"SELECT id FROM {table} WHERE devis_id = :d", d=d["id"]) == []
    with pytest.raises(DBAPIError):
        await _sql(
            b,
            "INSERT INTO lien_partage_devis (entreprise_id, devis_id, cree_par_utilisateur_id, "
            "token_hash, expire_le) VALUES (:e, :d, :u, repeat('a', 64), now() + interval '1 day')",
            e=a.entreprise_id, d=d["id"], u=b.utilisateur_id,
        )  # fmt: skip
    lignes_b = await _sql(b, "SELECT pdf_url FROM devis WHERE id = :d", d=d["id"])
    assert lignes_b == []  # RLS : le devis de A est invisible pour B
    assert str(a.entreprise_id) in (await _pdf_url(a, d["id"]) or "")


async def test_envoi_ne_choisit_jamais_le_dossier_s3(client: AsyncClient, compte: Compte) -> None:
    """La clé du PDF dérive du contexte tenant : aucun champ de la requête ne la fixe."""
    c = await _client(client, compte)
    d = await _valide(client, compte, c["id"])
    resp = await _envoyer(
        client, compte, d["id"], canal="MANUEL", pdf_url=f"pdfs/{UUID(int=0)}/x.pdf"
    )
    assert resp.status_code == 422  # champ inconnu refusé (extra="forbid")
