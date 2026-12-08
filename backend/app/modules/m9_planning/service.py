"""Règles métier du planning des interventions (E07, E22)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m4_clients import contrat as m4
from app.modules.m9_planning import repository as repo
from app.modules.m9_planning.schemas import (
    CompteurPlanning,
    InterventionCreate,
    InterventionOut,
    InterventionUpdate,
)

_INTROUVABLE = "Intervention introuvable"


async def _verifier_rattachements(
    s: AsyncSession, *, client_id: UUID | None, chantier_id: UUID | None
) -> UUID | None:
    """Vérifie via le contrat m4 que le client et le chantier existent dans le tenant."""
    if chantier_id is not None:
        chantier = await m4.trouver_chantier_actif(s, chantier_id)
        if chantier is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Chantier introuvable")
        if client_id is not None and chantier.client_id != client_id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Ce chantier n'appartient pas au client sélectionné.",
            )
        client_id = chantier.client_id
    elif client_id is not None:
        if await m4.trouver_client_actif(s, client_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Client introuvable")
    return client_id


async def lister(
    s: AsyncSession, *, du: datetime | None, au: datetime | None
) -> list[InterventionOut]:
    lignes = await repo.lister(s, du=du, au=au)
    return [InterventionOut.model_validate(lg) for lg in lignes]


async def compteur_jour(s: AsyncSession) -> CompteurPlanning:
    return CompteurPlanning(aujourd_hui=await repo.compter_jour(s))


async def creer(s: AsyncSession, data: InterventionCreate) -> InterventionOut:
    client_id = await _verifier_rattachements(
        s, client_id=data.client_id, chantier_id=data.chantier_id
    )
    iid = await repo.creer(
        s,
        {
            "titre": data.titre,
            "date_debut": data.date_debut,
            "date_fin": data.date_fin,
            "client_id": client_id,
            "chantier_id": data.chantier_id,
            "devis_id": data.devis_id,
            "statut": data.statut,
            "notes": data.notes or None,
        },
    )
    ligne = await repo.lire(s, iid)
    assert ligne is not None
    return InterventionOut.model_validate(ligne)


async def modifier(
    s: AsyncSession, intervention_id: UUID, data: InterventionUpdate
) -> InterventionOut:
    existante = await repo.lire(s, intervention_id)
    if existante is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _INTROUVABLE)

    champs: dict[str, Any] = data.model_dump(exclude_unset=True)
    nouveau_debut: datetime = champs.get("date_debut", existante["date_debut"])
    nouvelle_fin: datetime = champs.get("date_fin", existante["date_fin"])
    if nouvelle_fin <= nouveau_debut:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "La date de fin doit être postérieure à la date de début.",
        )

    if "client_id" in champs or "chantier_id" in champs:
        client_id = champs.get("client_id", existante["client_id"])
        chantier_id = champs.get("chantier_id", existante["chantier_id"])
        champs["client_id"] = await _verifier_rattachements(
            s, client_id=client_id, chantier_id=chantier_id
        )

    if "notes" in champs and champs["notes"] == "":
        champs["notes"] = None

    await repo.modifier(s, intervention_id, champs)
    ligne = await repo.lire(s, intervention_id)
    assert ligne is not None
    return InterventionOut.model_validate(ligne)


async def supprimer(s: AsyncSession, intervention_id: UUID) -> None:
    if not await repo.supprimer(s, intervention_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, _INTROUVABLE)


def _echapper_ics(texte: str) -> str:
    return (
        texte.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _date_ics(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def generer_ics(interventions: list[InterventionOut]) -> str:
    """Construit un fichier calendrier iCalendar (RFC 5545) importable dans Google Agenda."""
    maintenant = _date_ics(datetime.now(UTC))
    lignes: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Rudder//Planning Interventions//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Planning Rudder",
    ]
    for item in interventions:
        if item.statut == "ANNULEE":
            continue
        details_parties: list[str] = []
        if item.client_nom:
            details_parties.append(f"Client : {item.client_nom}")
        if item.chantier_libelle:
            details_parties.append(f"Chantier : {item.chantier_libelle}")
        if item.notes:
            details_parties.append(item.notes)
        lignes.extend(
            [
                "BEGIN:VEVENT",
                f"UID:intervention-{item.id}@rudder.fr",
                f"DTSTAMP:{maintenant}",
                f"DTSTART:{_date_ics(item.date_debut)}",
                f"DTEND:{_date_ics(item.date_fin)}",
                f"SUMMARY:{_echapper_ics(item.titre)}",
            ]
        )
        if item.chantier_adresse:
            lignes.append(f"LOCATION:{_echapper_ics(item.chantier_adresse)}")
        if details_parties:
            lignes.append(f"DESCRIPTION:{_echapper_ics(chr(10).join(details_parties))}")
        lignes.append("END:VEVENT")
    lignes.append("END:VCALENDAR")
    return "\r\n".join(lignes) + "\r\n"
