"""Module m3_catalogue : prestations, unités et types de ligne (US-24, US-25).

Les autres modules passent exclusivement par `contrat.py` (lecture seule).
"""

from app.modules.m3_catalogue.router import router

__all__ = ["router"]
