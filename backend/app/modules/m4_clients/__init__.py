"""Module m4_clients : fiches clients et chantiers (version minimale, DEC-021 à DEC-024).

Les autres modules passent exclusivement par `contrat.py` (lecture seule).
"""

from app.modules.m4_clients.router import router

__all__ = ["router"]
