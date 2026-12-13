"""SMS, plateforme agréée et Stripe : aucun simulateur hors développement (DEC-072)."""

from uuid import uuid4

import pytest

from app.core import sms
from app.core.config import MissingSettingError, Settings
from app.modules.m10_facturation import pdp
from app.modules.m11_abonnement import stripe_client

CHAMPS = ("SMS_PROVIDER", "PDP_PROVIDER", "STRIPE_MODE")


def _regler(monkeypatch: pytest.MonkeyPatch, **valeurs: str) -> None:
    for var in CHAMPS:
        monkeypatch.delenv(var, raising=False)
    for var, valeur in valeurs.items():
        monkeypatch.setenv(var, valeur)
    reglages = Settings(_env_file=None)
    for module in (sms, pdp, stripe_client):
        monkeypatch.setattr(module, "get_settings", lambda: reglages)


async def _tout_appeler() -> list[str]:
    """Noms des services qui ont refusé de simuler."""
    refus: list[str] = []
    try:
        await sms.get_sms_sender().send(sms.OutgoingSms(to="+33600000000", message="x"))
    except MissingSettingError:
        refus.append("sms")
    client_pdp = pdp.get_pdp_client()
    try:
        await client_pdp.deposer(
            numero="F-1",
            pdf_facturx=b"",
            xml_facturx=b"",
            siret_emetteur=None,
            siret_destinataire=None,
            identifiant_tiers=None,
        )
    except MissingSettingError:
        refus.append("depot")
    try:
        await client_pdp.consulter_statut("PDP-SIM-F-1")
    except MissingSettingError:
        refus.append("statut")
    stripe = stripe_client.get_stripe_client()
    try:
        await stripe.creer_checkout(
            entreprise_id=uuid4(),
            email="a@b.fr",
            customer_id=None,
            success_url="http://x",
            cancel_url="http://x",
            trial_days=14,
        )
    except MissingSettingError:
        refus.append("checkout")
    try:
        await stripe.creer_portail(customer_id="cus_1", return_url="http://x")
    except MissingSettingError:
        refus.append("portail")
    return refus


@pytest.mark.parametrize("env", ["production", "staging", "recette"])
async def test_simulateurs_refuses_hors_developpement(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    _regler(monkeypatch, APP_ENV=env)
    assert await _tout_appeler() == ["sms", "depot", "statut", "checkout", "portail"]


async def test_simulateurs_disponibles_en_developpement(monkeypatch: pytest.MonkeyPatch) -> None:
    _regler(monkeypatch, APP_ENV="development")
    assert await _tout_appeler() == []
