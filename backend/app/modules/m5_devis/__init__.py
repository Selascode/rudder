"""Module m5_devis : cycle de vie, moteur de calcul HT/TVA/TTC, validation, versions.

Les autres modules passent par ses services ; m5 lit m1, m3 et m4 par leurs contrats.
"""

from app.modules.m5_devis.router import router

__all__ = ["router"]
