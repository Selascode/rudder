"""Exporte le schéma OpenAPI du back-office M7 vers ``backend/openapi-backoffice.json``.

Schéma distinct de celui de l'API publique (DEC-046) : l'interface du back-office
(``frontend/src/backoffice``) en dérive ses types (``npm run api:types:backoffice``). Aucune
connexion à la base. ``tests/test_openapi_a_jour.py`` échoue si le fichier n'est plus à jour.

Usage : ``uv run python -m scripts.export_openapi_backoffice``
"""

import json
from pathlib import Path

from app.modules.m7_backoffice.app import app

CIBLE = Path(__file__).resolve().parents[1] / "openapi-backoffice.json"


def schema_json() -> str:
    """Schéma sérialisé de façon stable (clés triées, UTF-8, saut de ligne final)."""
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    CIBLE.write_text(schema_json(), encoding="utf-8")
    print(f"Schéma OpenAPI du back-office écrit dans {CIBLE}")


if __name__ == "__main__":
    main()
