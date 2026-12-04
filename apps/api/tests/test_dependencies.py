"""Pruebas de autenticación y consulta de usuarios."""

from contextlib import contextmanager

import psycopg
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from uniselecciones_api.core import dependencies
from uniselecciones_api.core.security import create_access_token


class FakeCursor:
    """Simula el cursor de PostgreSQL."""

    def __init__(self, account):
        self.account = account

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def execute(self, query, parameters):
        self.query = query
        self.parameters = parameters

    def fetchone(self):
        return self.account


class FakeConnection:
    """Simula una conexión de PostgreSQL."""

    def __init__(self, account):
        self.account = account

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def cursor(self, row_factory=None):
        return FakeCursor(self.account)


def make_account(
    *,
    active=True,
    role="jugador",
    requires_password_change=False,
):
    """Genera una cuenta sintética para las pruebas."""
    return {
        "id_usuario": 42,
        "id_univ": 1001,
        "nombre_completo": "Jugador de prueba",
        "correo": "jugador@ejemplo.com",
        "rol": role,
        "activo": active,
        "universidad": "Universidad de prueba",
        "requiere_cambio_clave": requires_password_change,
    }


def make_credentials(role="jugador"):
    """Genera credenciales con un JWT válido."""
    token = create_access_token(
        user_id=42,
        email="jugador@ejemplo.com",
        role=role,
    )
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


def make_request(method="GET", path="/auth/me"):
    """Genera una petición HTTP sintética."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    return Request(scope)


def patch_database(monkeypatch, account=None, error=None):
    """Simula el conector centralizado de PostgreSQL."""

    @contextmanager
    def fake_connect_db():
        if error is not None:
            raise error

        yield FakeConnection(account)

    monkeypatch.setattr(
        dependencies,
        "connect_db",
        fake_connect_db,
    )


def test_missing_token_returns_401():
    """Una petición sin credenciales debe rechazarse."""
    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(make_request(), None)

    assert error.value.status_code == 401


def test_invalid_token_returns_401():
    """Un JWT inválido debe rechazarse."""
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="token-invalido",
    )

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(make_request(), credentials)

    assert error.value.status_code == 401


def test_missing_account_returns_401(monkeypatch):
    """Un usuario inexistente no debe autenticarse."""
    patch_database(monkeypatch, account=None)

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(make_request(), make_credentials())

    assert error.value.status_code == 401


def test_inactive_account_returns_403(monkeypatch):
    """Una cuenta desactivada debe perder el acceso."""
    patch_database(
        monkeypatch,
        account=make_account(active=False),
    )

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(make_request(), make_credentials())

    assert error.value.status_code == 403


def test_active_user_is_authenticated(monkeypatch):
    """Una cuenta activa debe obtener su identidad desde PostgreSQL."""
    patch_database(monkeypatch, account=make_account())

    user = dependencies.get_current_user(
        make_request(),
        make_credentials(),
    )

    assert user.id_usuario == 42
    assert user.id_univ == 1001
    assert user.rol == "jugador"
    assert user.correo == "jugador@ejemplo.com"


def test_changed_role_invalidates_old_token(monkeypatch):
    """Un cambio de rol debe invalidar el token anterior."""
    patch_database(
        monkeypatch,
        account=make_account(role="entrenador"),
    )

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(
            make_request(),
            make_credentials(role="jugador"),
        )

    assert error.value.status_code == 401


def test_password_change_required_blocks_other_routes(monkeypatch):
    """Una clave temporal debe impedir el acceso a otras rutas."""
    patch_database(
        monkeypatch,
        account=make_account(requires_password_change=True),
    )

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(
            make_request(),
            make_credentials(),
        )

    assert error.value.status_code == 403
    assert error.value.detail == ("Cambia tu contraseña temporal antes de continuar.")


def test_password_change_required_allows_change_password(monkeypatch):
    """La ruta de cambio de contraseña debe seguir disponible."""
    patch_database(
        monkeypatch,
        account=make_account(requires_password_change=True),
    )

    user = dependencies.get_current_user(
        make_request(
            method="POST",
            path="/auth/change-password",
        ),
        make_credentials(),
    )

    assert user.id_usuario == 42
    assert user.requiere_cambio_clave is True


def test_database_error_returns_503(monkeypatch):
    """Un fallo de PostgreSQL debe producir un error controlado."""
    patch_database(
        monkeypatch,
        error=psycopg.OperationalError("Error simulado"),
    )

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(
            make_request(),
            make_credentials(),
        )

    assert error.value.status_code == 503
