"""Le schéma OpenAPI commité (source des types du frontend) suit l'API réelle."""

from scripts.export_openapi import CIBLE, schema_json


def test_openapi_json_a_jour() -> None:
    assert CIBLE.exists(), "backend/openapi.json absent : uv run python -m scripts.export_openapi"
    assert CIBLE.read_text(encoding="utf-8") == schema_json(), (
        "backend/openapi.json n'est plus à jour : uv run python -m scripts.export_openapi"
    )
