"""Pruebas HTTP del diagnóstico institucional de MongoDB."""

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from uniselecciones_api.api.routes import mongo_diagnostics
from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.main import app
from uniselecciones_api.schemas.auth import AuthenticatedUser


def _user(role: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        id_usuario=42,
        id_univ=1001,
        nombre_completo="Usuario de prueba",
        correo="usuario@ejemplo.com",
        rol=role,
        universidad="Universidad de prueba",
    )


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: _user("institucion")
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def test_institution_can_verify_mongodb_write_read_delete(client, monkeypatch):
    monkeypatch.setattr(
        mongo_diagnostics,
        "verify_write_read_delete",
        lambda: None,
    )

    response = client.post("/institucion/integraciones/mongodb/verificar")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "operations": ["write", "read", "delete"],
    }


def test_mongodb_unavailable_returns_controlled_503(client, monkeypatch):
    def unavailable():
        raise ServerSelectionTimeoutError("private connection detail")

    monkeypatch.setattr(
        mongo_diagnostics,
        "verify_write_read_delete",
        unavailable,
    )

    response = client.post("/institucion/integraciones/mongodb/verificar")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "MongoDB no está disponible para lectura y escritura."
    )
    assert "private connection detail" not in response.text


def test_non_institution_role_cannot_run_mongodb_diagnostic(monkeypatch):
    app.dependency_overrides[get_current_user] = lambda: _user("entrenador")
    monkeypatch.setattr(
        mongo_diagnostics,
        "verify_write_read_delete",
        lambda: pytest.fail("El rol entrenador no debe acceder a MongoDB"),
    )

    try:
        with TestClient(app) as client:
            response = client.post("/institucion/integraciones/mongodb/verificar")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 403
