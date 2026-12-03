"""Recherche textuelle partagée par les listes de l'API (DEC-023).

« Contient », casse et accents ignorés : colonne et saisie passent toutes deux par la
fonction SQL `normaliser_recherche` (migration 0007, DEC-038), couverte par les index
trigrammes. 200 résultats par page au plus.
"""

LIMITE_LISTE = 200


def motif_contient(q: str) -> str:
    """Motif LIKE « contient » avec %, _ et \\ échappés (la saisie reste du texte)."""
    echappe = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{echappe}%"
