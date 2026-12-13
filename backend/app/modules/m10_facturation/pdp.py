"""Adaptateur Plateforme de Dématérialisation Partenaire (PDP, US-41).

* ``simulateur`` : dépôt et suivi simulés en local (rejet simulé si SIRET client =
  00000000000000), refusés hors développement (DEC-072).
* ``http`` : client REST générique vers une PDP configurée par ``PDP_BASE_URL`` / ``PDP_API_KEY``.
"""

from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import MissingSettingError, get_settings


@dataclass(frozen=True, slots=True)
class ResultatPdp:
    statut: str  # DEPOSEE | ACCEPTEE_PDP | REJETEE_PDP | ENCAISSEE
    reference: str | None = None
    erreur: str | None = None


class PdpClient(Protocol):
    async def deposer(
        self,
        *,
        numero: str,
        pdf_facturx: bytes,
        xml_facturx: bytes,
        siret_emetteur: str | None,
        siret_destinataire: str | None,
        identifiant_tiers: str | None,
    ) -> ResultatPdp: ...

    async def consulter_statut(self, reference: str) -> ResultatPdp: ...


class SimulateurPdpClient:
    async def deposer(
        self,
        *,
        numero: str,
        pdf_facturx: bytes,
        xml_facturx: bytes,
        siret_emetteur: str | None,
        siret_destinataire: str | None,
        identifiant_tiers: str | None,
    ) -> ResultatPdp:
        get_settings().refuser_simulateur("PDP_PROVIDER")
        _ = (pdf_facturx, xml_facturx, siret_emetteur, identifiant_tiers)
        if siret_destinataire == "00000000000000":
            return ResultatPdp(
                statut="REJETEE_PDP",
                reference=f"PDP-REJ-{numero}",
                erreur="SIRET destinataire refusé par l'annuaire PDP (00000000000000).",
            )
        return ResultatPdp(statut="DEPOSEE", reference=f"PDP-SIM-{numero}")

    async def consulter_statut(self, reference: str) -> ResultatPdp:
        get_settings().refuser_simulateur("PDP_PROVIDER")
        if reference.startswith("PDP-REJ-"):
            return ResultatPdp(
                statut="REJETEE_PDP",
                reference=reference,
                erreur="Facture rejetée par la PDP partenaire.",
            )
        return ResultatPdp(statut="ACCEPTEE_PDP", reference=reference)


class HttpPdpClient:
    async def deposer(
        self,
        *,
        numero: str,
        pdf_facturx: bytes,
        xml_facturx: bytes,
        siret_emetteur: str | None,
        siret_destinataire: str | None,
        identifiant_tiers: str | None,
    ) -> ResultatPdp:
        settings = get_settings()
        if not settings.PDP_BASE_URL:
            raise MissingSettingError("PDP_BASE_URL requis lorsque PDP_PROVIDER=http")
        headers: dict[str, str] = {}
        if settings.PDP_API_KEY is not None:
            headers["Authorization"] = f"Bearer {settings.PDP_API_KEY.get_secret_value()}"
        url = f"{settings.PDP_BASE_URL.rstrip('/')}/invoices"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                url,
                headers=headers,
                data={
                    "numero": numero,
                    "siret_emetteur": siret_emetteur or "",
                    "siret_destinataire": siret_destinataire or "",
                    "identifiant_tiers": identifiant_tiers or "",
                },
                files={
                    "pdf": (f"Facture-{numero}.pdf", pdf_facturx, "application/pdf"),
                    "xml": ("factur-x.xml", xml_facturx, "text/xml"),
                },
            )
            resp.raise_for_status()
            body = resp.json()
        return ResultatPdp(
            statut=str(body.get("statut") or "DEPOSEE"),
            reference=str(body.get("reference") or numero),
            erreur=body.get("erreur"),
        )

    async def consulter_statut(self, reference: str) -> ResultatPdp:
        settings = get_settings()
        if not settings.PDP_BASE_URL:
            raise MissingSettingError("PDP_BASE_URL requis lorsque PDP_PROVIDER=http")
        headers: dict[str, str] = {}
        if settings.PDP_API_KEY is not None:
            headers["Authorization"] = f"Bearer {settings.PDP_API_KEY.get_secret_value()}"
        url = f"{settings.PDP_BASE_URL.rstrip('/')}/invoices/{reference}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            body = resp.json()
        return ResultatPdp(
            statut=str(body.get("statut") or "ACCEPTEE_PDP"),
            reference=reference,
            erreur=body.get("erreur"),
        )


def get_pdp_client() -> PdpClient:
    if get_settings().PDP_PROVIDER.strip().lower() == "http":
        return HttpPdpClient()
    return SimulateurPdpClient()
