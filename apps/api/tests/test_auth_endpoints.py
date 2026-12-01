"""Pruebas adicionales para los endpoints de autenticación."""

from types import SimpleNamespace

import psycopg
from fastapi.testclient import TestClient

from uniselecciones_api.api.routes import auth
from uniselecciones_api.main import app


class FakeCursor:
    """Simula las operaciones de un cursor PostgreSQL."""

    def __init__(
        self,
        results=(),
        *,
        fail_on_execute=None,
        execute_error=None,
    ):
        self.results = iter(results)
        self.executions = []
        self.fail_on_execute = fail_on_execute
        self.execute_error = execute_error

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def execute(self, query, parameters=None):
        self.executions.append((query, parameters))

        if len(self.executions) == self.fail_on_execute:
            raise self.execute_error

    def fetchone(self):
        return next(self.results, None)


class FakeConnection:
    """Simula una conexión PostgreSQL."""

    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def cursor(self, row_factory=None):
        return self.fake_cursor


def make_account(active=True):
    """Genera una cuenta sintética para las pruebas."""

    return {
        "id_usuario": 42,
        "id_univ": 1001,
        "nombre_completo": "Usuario de prueba",
        "correo": "usuario@ejemplo.com",
        "rol": "institucion",
        "hash_clave": "hash-sintetico",
        "activo": active,
        "universidad": "Universidad de prueba",
        "requiere_cambio_clave": False,
    }


def patch_settings(monkeypatch):
    """Configura valores controlados para las pruebas."""

    monkeypatch.setattr(
        auth,
        "settings",
        SimpleNamespace(
            region_nodo="AGS",
            access_token_minutes=30,
        ),
    )


def patch_database(monkeypatch, cursor):
    """Sustituye PostgreSQL por un cursor simulado."""

    monkeypatch.setattr(
        auth,
        "connect_db",
        lambda: FakeConnection(cursor),
    )


def patch_authenticated_user(monkeypatch):
    """Simula un usuario autenticado para cambiar su contraseña."""

    user = auth.AuthenticatedUser(
        id_usuario=42,
        id_univ=1001,
        nombre_completo="Usuario de prueba",
        correo="usuario@ejemplo.com",
        rol="institucion",
        universidad="Universidad de prueba",
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        auth.get_current_user,
        lambda: user,
    )


# LOGIN


def test_login_with_valid_credentials_returns_200(monkeypatch):
    """Las credenciales válidas deben devolver un JWT."""

    patch_settings(monkeypatch)
    patch_database(monkeypatch, FakeCursor([make_account()]))

    monkeypatch.setattr(auth, "verify_password", lambda password, hashed: True)
    monkeypatch.setattr(
        auth,
        "create_access_token",
        lambda **kwargs: "jwt-sintetico",
    )

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == "jwt-sintetico"
    assert response.json()["user"]["id_usuario"] == 42


def test_login_with_wrong_password_returns_401(monkeypatch):
    """Una contraseña incorrecta debe ser rechazada."""

    patch_database(monkeypatch, FakeCursor([make_account()]))
    monkeypatch.setattr(auth, "verify_password", lambda *args: False)

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "Incorrecta#123",
        },
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_login_with_unknown_email_returns_401(monkeypatch):
    """Un correo inexistente debe recibir la misma respuesta de autenticación."""

    patch_database(monkeypatch, FakeCursor([None]))

    dummy_checks = []
    monkeypatch.setattr(
        auth,
        "perform_dummy_password_check",
        lambda password: dummy_checks.append(password),
    )

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "inexistente@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 401
    assert dummy_checks == ["ClaveSegura#123"]


def test_login_with_inactive_account_returns_403(monkeypatch):
    """Una cuenta desactivada no debe poder iniciar sesión."""

    patch_database(monkeypatch, FakeCursor([make_account(active=False)]))
    monkeypatch.setattr(auth, "verify_password", lambda *args: True)

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 403


def test_login_database_error_returns_503(monkeypatch):
    """Un error de PostgreSQL debe devolver HTTP 503."""

    def database_failure():
        raise psycopg.OperationalError("Error simulado")

    monkeypatch.setattr(auth, "connect_db", database_failure)

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 503


# REGISTER


def register_payload():
    """Genera datos sintéticos para registrar una institución."""

    return {
        "nombre_completo": "Usuario de prueba",
        "email": "institucion@ejemplo.com",
        "password": "ClaveSegura#123",
        "id_univ": 1001,
    }


def make_university(region="AGS"):
    """Genera una universidad sintética."""

    return {
        "id_univ": 1001,
        "nombre": "Universidad de prueba",
        "region": region,
    }


def test_register_with_valid_data_returns_201(monkeypatch):
    """Una institución válida debe poder crear su cuenta."""

    patch_settings(monkeypatch)

    inserted_account = {
        "id_usuario": 43,
        "id_univ": 1001,
        "nombre_completo": "Usuario de prueba",
        "correo": "institucion@ejemplo.com",
        "rol": "institucion",
    }

    cursor = FakeCursor(
        [
            make_university(),
            inserted_account,
        ]
    )
    patch_database(monkeypatch, cursor)

    monkeypatch.setattr(
        auth,
        "hash_password",
        lambda password: "hash-generado",
    )
    monkeypatch.setattr(
        auth,
        "create_access_token",
        lambda **kwargs: "jwt-registro",
    )

    response = TestClient(app).post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 201
    assert response.json()["access_token"] == "jwt-registro"
    assert response.json()["user"]["id_usuario"] == 43

    assert len(cursor.executions) == 2
    assert cursor.executions[1][1][3] == "hash-generado"


def test_register_unknown_university_returns_422(monkeypatch):
    """No debe registrarse una institución fuera del catálogo."""

    patch_database(monkeypatch, FakeCursor([None]))

    response = TestClient(app).post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 422


def test_register_wrong_region_returns_422(monkeypatch):
    """La API debe rechazar universidades pertenecientes a otro nodo."""

    patch_settings(monkeypatch)
    patch_database(monkeypatch, FakeCursor([make_university(region="JAL")]))

    response = TestClient(app).post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 422
    assert "nodo JAL" in response.json()["detail"]


def test_register_duplicate_email_returns_409(monkeypatch):
    """Un correo duplicado debe producir HTTP 409."""

    patch_settings(monkeypatch)

    cursor = FakeCursor(
        [make_university()],
        fail_on_execute=2,
        execute_error=psycopg.errors.UniqueViolation("Correo duplicado"),
    )
    patch_database(monkeypatch, cursor)

    monkeypatch.setattr(auth, "hash_password", lambda password: "hash")

    response = TestClient(app).post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 409


def test_register_database_error_returns_503(monkeypatch):
    """Un fallo de PostgreSQL debe producir HTTP 503."""

    def database_failure():
        raise psycopg.OperationalError("Error simulado")

    monkeypatch.setattr(auth, "connect_db", database_failure)

    response = TestClient(app).post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 503


# CHANGE PASSWORD


def test_change_password_success_returns_200(monkeypatch):
    """Una contraseña válida debe actualizarse correctamente."""

    patch_authenticated_user(monkeypatch)

    cursor = FakeCursor([{"hash_clave": "hash-actual"}])
    patch_database(monkeypatch, cursor)

    monkeypatch.setattr(auth, "verify_password", lambda *args: True)
    monkeypatch.setattr(
        auth,
        "hash_password",
        lambda password: "hash-nuevo",
    )

    response = TestClient(app).post(
        "/auth/change-password",
        json={
            "clave_actual": "ClaveActual#123",
            "clave_nueva": "ClaveNueva#123",
        },
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Contraseña actualizada."

    assert len(cursor.executions) == 2
    assert "requiere_cambio_clave = false" in cursor.executions[1][0]
    assert cursor.executions[1][1] == ("hash-nuevo", 42)


def test_change_password_wrong_current_password_returns_400(monkeypatch):
    """Una contraseña actual incorrecta debe ser rechazada."""

    patch_authenticated_user(monkeypatch)
    patch_database(monkeypatch, FakeCursor([{"hash_clave": "hash-actual"}]))

    monkeypatch.setattr(auth, "verify_password", lambda *args: False)

    response = TestClient(app).post(
        "/auth/change-password",
        json={
            "clave_actual": "Incorrecta#123",
            "clave_nueva": "ClaveNueva#123",
        },
    )

    assert response.status_code == 400


def test_change_password_without_active_account_returns_400(monkeypatch):
    """No debe cambiarse la contraseña de una cuenta inexistente o inactiva."""

    patch_authenticated_user(monkeypatch)
    patch_database(monkeypatch, FakeCursor([None]))

    response = TestClient(app).post(
        "/auth/change-password",
        json={
            "clave_actual": "ClaveActual#123",
            "clave_nueva": "ClaveNueva#123",
        },
    )

    assert response.status_code == 400


def test_change_password_database_error_returns_503(monkeypatch):
    """Un error de PostgreSQL debe producir HTTP 503."""

    patch_authenticated_user(monkeypatch)

    def database_failure():
        raise psycopg.OperationalError("Error simulado")

    monkeypatch.setattr(auth, "connect_db", database_failure)

    response = TestClient(app).post(
        "/auth/change-password",
        json={
            "clave_actual": "ClaveActual#123",
            "clave_nueva": "ClaveNueva#123",
        },
    )

    assert response.status_code == 503


def test_login_wrong_password_records_security_event(monkeypatch):
    """Registra un evento cuando la contraseña es incorrecta."""

    patch_database(monkeypatch, FakeCursor([make_account()]))
    monkeypatch.setattr(auth, "verify_password", lambda *args: False)

    events = []
    monkeypatch.setattr(
        auth,
        "record_login_failure",
        lambda ip, reason: events.append((ip, reason)),
    )

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "Incorrecta#123",
        },
    )

    assert response.status_code == 401
    assert len(events) == 1
    assert events[0][1] == "invalid_credentials"


def test_login_unknown_email_records_security_event(monkeypatch):
    """Registra un evento cuando el correo no existe."""

    patch_database(monkeypatch, FakeCursor([None]))
    monkeypatch.setattr(
        auth,
        "perform_dummy_password_check",
        lambda password: None,
    )

    events = []
    monkeypatch.setattr(
        auth,
        "record_login_failure",
        lambda ip, reason: events.append((ip, reason)),
    )

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "inexistente@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 401
    assert len(events) == 1
    assert events[0][1] == "invalid_credentials"


def test_login_inactive_account_records_security_event(monkeypatch):
    """Registra un evento diferente para una cuenta desactivada."""

    patch_database(
        monkeypatch,
        FakeCursor([make_account(active=False)]),
    )
    monkeypatch.setattr(auth, "verify_password", lambda *args: True)

    events = []
    monkeypatch.setattr(
        auth,
        "record_login_failure",
        lambda ip, reason: events.append((ip, reason)),
    )

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 403
    assert len(events) == 1
    assert events[0][1] == "inactive_account"


def test_successful_login_does_not_record_failure(monkeypatch):
    """Un inicio de sesión correcto no genera eventos de fallo."""

    patch_settings(monkeypatch)
    patch_database(monkeypatch, FakeCursor([make_account()]))

    monkeypatch.setattr(auth, "verify_password", lambda *args: True)
    monkeypatch.setattr(
        auth,
        "create_access_token",
        lambda **kwargs: "jwt-sintetico",
    )

    events = []
    monkeypatch.setattr(
        auth,
        "record_login_failure",
        lambda ip, reason: events.append((ip, reason)),
    )

    response = TestClient(app).post(
        "/auth/login",
        json={
            "email": "usuario@ejemplo.com",
            "password": "ClaveSegura#123",
        },
    )

    assert response.status_code == 200
    assert events == []
