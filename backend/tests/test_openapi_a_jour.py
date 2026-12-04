"""Les schémas OpenAPI commités (sources des types du frontend) suivent les API réelles."""

import json

from scripts import export_openapi, export_openapi_backoffice


def test_openapi_json_a_jour() -> None:
    cible = export_openapi.CIBLE
    assert cible.exists(), "backend/openapi.json absent : uv run python -m scripts.export_openapi"
    assert cible.read_text(encoding="utf-8") == export_openapi.schema_json(), (
        "backend/openapi.json n'est plus à jour : uv run python -m scripts.export_openapi"
    )


def test_openapi_backoffice_json_a_jour() -> None:
    cible = export_openapi_backoffice.CIBLE
    commande = "uv run python -m scripts.export_openapi_backoffice"
    assert cible.exists(), f"backend/openapi-backoffice.json absent : {commande}"
    assert cible.read_text(encoding="utf-8") == export_openapi_backoffice.schema_json(), (
        f"backend/openapi-backoffice.json n'est plus à jour : {commande}"
    )


def test_schemas_disjoints() -> None:
    """Aucune route du back-office dans le schéma public, aucune route publique dans l'autre."""
    public = set(json.loads(export_openapi.schema_json())["paths"])
    back_office = set(json.loads(export_openapi_backoffice.schema_json())["paths"])
    assert public & back_office == {"/health"}
