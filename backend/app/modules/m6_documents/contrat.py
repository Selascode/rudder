"""Contrat public de m6_documents : génération du PDF après validation et relances auto."""

from app.modules.m6_documents.service import envoyer_relance_auto, generer_apres_validation

__all__ = ["envoyer_relance_auto", "generer_apres_validation"]
