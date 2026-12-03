"""Module m2_ia : capture vocale/écrite idempotente, file PostgreSQL et worker IA.

m2 lit m1 (consentement), m3 (catalogue sans prix, rapprochement) et écrit les brouillons
par le contrat de m5 : il ne touche aucune table d'un autre module.
"""

from app.modules.m2_ia.router import router

__all__ = ["router"]
