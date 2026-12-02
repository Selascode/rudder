"""Recherche textuelle partagée par les listes de l'API (DEC-023).

« Contient », casse ignorée, accents pris en compte ; pas de pagination : 200 résultats
au plus (recherche sans accents et pagination : prérequis de l'import CSV et de M2).
"""

LIMITE_LISTE = 200


def motif_contient(q: str) -> str:
    """Motif LIKE « contient » avec %, _ et \\ échappés (la saisie reste du texte)."""
    echappe = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{echappe}%"
