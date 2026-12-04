"""Pruebas para el cifrado de los datos de lesiones."""

from datetime import date

import pytest
from fastapi import HTTPException

from uniselecciones_api.api.routes import coach, workspace
from uniselecciones_api.schemas.auth import AuthenticatedUser


class FakeDatabase:
    """Simula las respuestas necesarias de PostgreSQL."""

    def __init__(self, mode):
        self.mode = mode
        self.queries = []
        self.injury = {
            "id_lesion": 1,
            "id_jugador": 100,
            "tipo": "Esguince",
            "fecha": date(2026, 11, 28),
            "dias_baja": 14,
            "estado": "activa",
            "observacion": "Observación de prueba",
        }

        self.responses = {
            "FROM uniselecciones.seleccion AS s": [
                {"id_seleccion": 10, "nombre": "Selección de prueba"}
            ],
            "FROM uniselecciones.jugador AS j": [
                {
                    "id_jugador": 100,
                    "id_seleccion": 10,
                    "nombre": "Jugador de prueba",
                }
            ],
            "FROM uniselecciones.entrenamiento AS e": [],
            "FROM uniselecciones.partido AS p": [],
            "FROM uniselecciones.lesion AS l": [self.injury],
            "FROM uniselecciones.rutina AS r": [],
            "FROM uniselecciones.estadistica AS e": [],
        }

        self.inserted_injury = False
        self.allow_injury = True
        self.allow_recovery = True
        self.recovered_injury = False


class FakeCursor:
    """Simula la ejecución y los resultados de las consultas."""

    def __init__(self, database):
        self.database = database
        self.fetchone_result = None
        self.fetchall_result = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def execute(self, query, parameters=()):
        normalized = " ".join(query.split())
        self.database.queries.append((normalized, parameters))

        if "INSERT INTO uniselecciones.lesion" in normalized:
            if self.database.allow_injury:
                self.database.inserted_injury = True
                self.fetchone_result = self.database.injury
            return
        if "UPDATE uniselecciones.lesion AS l" in normalized:
            if self.database.allow_recovery:
                self.database.recovered_injury = True
                self.fetchone_result = {
                    "id_lesion": 1,
                    "id_jugador": 100,
                    "estado": "recuperada",
                }
            return
        if self.database.mode == "workspace":
            for marker, response in self.database.responses.items():
                if marker in normalized:
                    self.fetchall_result = response
                    return

        raise AssertionError(f"Consulta inesperada: {normalized}")

    def fetchone(self):
        return self.fetchone_result

    def fetchall(self):
        return self.fetchall_result


class FakeConnection:
    """Simula una conexión a PostgreSQL."""

    def __init__(self, database):
        self.database = database

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def cursor(self, row_factory=None):
        return FakeCursor(self.database)


def make_coach():
    """Genera un entrenador autenticado ficticio."""

    return AuthenticatedUser(
        id_usuario=42,
        id_univ=1001,
        nombre_completo="Entrenador de prueba",
        correo="entrenador@ejemplo.com",
        rol="entrenador",
        universidad="Universidad de prueba",
    )


def test_create_injury_encrypts_sensitive_fields(monkeypatch):
    """El registro cifra tipo y observación antes de almacenarlos."""

    database = FakeDatabase(mode="insert")
    monkeypatch.setattr(
        coach,
        "connect_db",
        lambda: FakeConnection(database),
    )

    request = coach.InjuryCreateRequest(
        id_jugador=100,
        tipo="Esguince",
        fecha=date(2026, 11, 28),
        dias_baja=14,
        observacion="Observación de prueba",
    )

    result = coach.create_injury(request, make_coach())

    assert database.inserted_injury
    assert result["tipo"] == "Esguince"

    query, parameters = database.queries[0]

    assert query.count("uniselecciones.fn_cifrar(%s)") == 2
    assert "uniselecciones.fn_descifrar(tipo) AS tipo" in query
    assert "s.id_entrenador = %s" in query
    assert "s.activa = true" in query

    assert parameters == (
        "Esguince",
        date(2026, 11, 28),
        14,
        "Observación de prueba",
        100,
        42,
    )


def test_workspace_returns_decrypted_injury_type(monkeypatch):
    """Workspace consulta los datos de lesiones mediante descifrado."""

    database = FakeDatabase(mode="workspace")
    monkeypatch.setattr(
        workspace,
        "connect_db",
        lambda: FakeConnection(database),
    )

    result = workspace.get_workspace(make_coach())

    assert result["lesiones"] == [database.injury]

    injury_queries = [
        (query, parameters)
        for query, parameters in database.queries
        if "FROM uniselecciones.lesion AS l" in query
    ]

    assert len(injury_queries) == 1

    query, parameters = injury_queries[0]

    assert "uniselecciones.fn_descifrar(l.tipo) AS tipo" in query
    assert "uniselecciones.fn_descifrar(l.observacion_cif)" in query
    assert "WHERE l.id_jugador = ANY(%s::bigint[])" in query
    assert parameters == ([100],)


def test_create_injury_returns_404_when_player_not_authorized(monkeypatch):
    """Rechaza el registro cuando el jugador no está autorizado."""

    database = FakeDatabase(mode="insert")
    database.allow_injury = False

    monkeypatch.setattr(
        coach,
        "connect_db",
        lambda: FakeConnection(database),
    )

    request = coach.InjuryCreateRequest(
        id_jugador=200,
        tipo="Esguince",
        fecha=date(2026, 11, 28),
        dias_baja=14,
        observacion="Observación de prueba",
    )

    with pytest.raises(HTTPException) as error:
        coach.create_injury(request, make_coach())

    assert error.value.status_code == 404
    assert not database.inserted_injury


def test_recover_injury_returns_404_when_not_authorized(monkeypatch):
    """Rechaza la recuperación de una lesión fuera de la selección."""

    database = FakeDatabase(mode="recovery")
    database.allow_recovery = False

    monkeypatch.setattr(
        coach,
        "connect_db",
        lambda: FakeConnection(database),
    )

    with pytest.raises(HTTPException) as error:
        coach.recover_injury(999, make_coach())

    assert error.value.status_code == 404
    assert not database.recovered_injury

    query, parameters = database.queries[-1]
    assert "s.id_entrenador = %s" in query
    assert parameters == (999, 42)
