"""Pruebas HTTP de las consultas regionales."""

from fastapi.testclient import TestClient

from uniselecciones_api.api.routes import regional as regional_routes
from uniselecciones_api.core import dependencies
from uniselecciones_api.core.regional_queries import RegionalQueryUnavailable
from uniselecciones_api.main import app
from uniselecciones_api.schemas.auth import AuthenticatedUser


def make_user():
    """Genera un usuario autenticado de prueba."""
    return AuthenticatedUser(
        id_usuario=42,
        id_univ=1001,
        nombre_completo="Usuario de prueba",
        correo="usuario@ejemplo.com",
        rol="institucion",
        universidad="Universidad de prueba",
    )


def test_regional_summary_without_token_returns_401():
    """La ruta debe rechazar solicitudes sin autenticación."""
    client = TestClient(app)

    response = client.get("/regional/jugadores/resumen")

    assert response.status_code == 401


def test_regional_summary_returns_aggregated_results(monkeypatch):
    """La ruta debe devolver el resumen combinado de las regiones."""
    monkeypatch.setitem(
        app.dependency_overrides,
        dependencies.get_current_user,
        lambda: make_user(),
    )
    monkeypatch.setattr(
        regional_routes,
        "fetch_all_regional_players",
        lambda: {
            "completa": True,
            "nodos_consultados": ["AGS", "JAL", "ZAC"],
            "total": 3,
            "jugadores": [
                {"region": "AGS"},
                {"region": "JAL"},
                {"region": "ZAC"},
            ],
        },
    )

    client = TestClient(app)
    response = client.get("/regional/jugadores/resumen")

    assert response.status_code == 200
    assert response.json() == {
        "completa": True,
        "nodos_consultados": ["AGS", "JAL", "ZAC"],
        "total_jugadores": 3,
        "jugadores_por_region": {
            "AGS": 1,
            "JAL": 1,
            "ZAC": 1,
        },
    }


def test_regional_summary_returns_503_when_node_is_unavailable(monkeypatch):
    """La ruta debe informar cuando un nodo regional no responde."""
    monkeypatch.setitem(
        app.dependency_overrides,
        dependencies.get_current_user,
        lambda: make_user(),
    )

    def unavailable_query():
        raise RegionalQueryUnavailable(["JAL"])

    monkeypatch.setattr(
        regional_routes,
        "fetch_all_regional_players",
        unavailable_query,
    )

    client = TestClient(app)
    response = client.get("/regional/jugadores/resumen")

    assert response.status_code == 503
    assert response.json()["detail"]["regiones_no_disponibles"] == ["JAL"]
