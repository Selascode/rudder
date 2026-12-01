"""Exporte le schéma OpenAPI de l'API vers ``backend/openapi.json``.

Aucune connexion à la base n'est ouverte : seul le schéma FastAPI est sérialisé.
Le frontend en dérive ses types (``npm run api:types``). Le test
``tests/test_openapi_a_jour.py`` échoue si le fichier commité n'est plus à jour.

Usage : ``uv run python -m scripts.export_openapi``
"""

import json
from pathlib import Path

from app.main import app

CIBLE = Path(__file__).resolve().parents[1] / "openapi.json"


def schema_json() -> str:
    """Schéma OpenAPI sérialisé de façon stable (clés triées, UTF-8, saut de ligne final)."""
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    CIBLE.write_text(schema_json(), encoding="utf-8")
    print(f"Schéma OpenAPI écrit dans {CIBLE}")


if __name__ == "__main__":
    main()
