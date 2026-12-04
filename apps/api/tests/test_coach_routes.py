"""Pruebas de autorización para las operaciones del entrenador."""

import pytest
from fastapi import HTTPException

from uniselecciones_api.api.routes import coach
from uniselecciones_api.schemas.auth import AuthenticatedUser


class FakeDatabase:
    """Base de datos ficticia para probar los resultados de partidos."""

    def __init__(self, match=None):
        self.match = match or {
            "id_partido": 900,
            "id_sel_local": 10,
            "id_sel_visita": 20,
            "id_seleccion_calendario": 10,
        }

        self.players = [
            {"id_jugador": 100, "id_seleccion": 10, "id_entrenador": 42},
            {"id_jugador": 101, "id_seleccion": 11, "id_entrenador": 42},
            {"id_jugador": 200, "id_seleccion": 20, "id_entrenador": 99},
            {"id_jugador": 300, "id_seleccion": 30, "id_entrenador": 99},
        ]

        self.player_query = ""
        self.player_parameters = ()
        self.match_updates = 0
        self.statistics = []


class FakeCursor:
    """Simula las consultas necesarias para registrar resultados."""

    def __init__(self, database):
        self.database = database
        self.fetchone_result = None
        self.fetchall_result = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def execute(self, query, parameters):
        normalized_query = " ".join(query.split())

        if "FROM uniselecciones.partido AS p" in normalized_query:
            self.fetchone_result = self.database.match

        elif "SELECT j.id_jugador" in normalized_query:
            self.database.player_query = normalized_query
            self.database.player_parameters = parameters

            coach_id = parameters[0]

            # La consulta actual limita a los jugadores de la selección
            # asociada al calendario del partido.
            participating_selection = None

            if "AND s.id_seleccion = %s" in normalized_query:
                participating_selection = parameters[1]

            self.fetchall_result = [
                {"id_jugador": player["id_jugador"]}
                for player in self.database.players
                if player["id_entrenador"] == coach_id
                and (
                    participating_selection is None
                    or player["id_seleccion"] == participating_selection
                )
            ]

        elif "UPDATE uniselecciones.partido" in normalized_query:
            self.database.match_updates += 1

            self.fetchone_result = {
                **self.database.match,
                "marcador_local": parameters[0],
                "marcador_visita": parameters[1],
                "estado": "finalizado",
            }

        elif "INSERT INTO uniselecciones.estadistica" in normalized_query:
            self.database.statistics.append(parameters)

        else:
            raise AssertionError(f"Consulta inesperada: {normalized_query}")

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


def make_request(player_id):
    """Genera un resultado con estadísticas de un jugador."""

    return coach.MatchResultRequest(
        marcador_local=78,
        marcador_visita=71,
        estadisticas=[
            coach.PlayerStatistic(
                id_jugador=player_id,
                metrica="puntos",
                valor=25,
            )
        ],
    )


def patch_database(monkeypatch, database):
    """Inyecta una conexión ficticia en el módulo de entrenadores."""

    monkeypatch.setattr(
        coach,
        "connect_db",
        lambda: FakeConnection(database),
    )


def test_coach_can_register_statistics_for_participating_player(monkeypatch):
    """El entrenador puede registrar estadísticas de su selección participante."""

    database = FakeDatabase()
    patch_database(monkeypatch, database)

    result = coach.record_match_result(
        900,
        make_request(100),
        make_coach(),
    )

    assert result["id_partido"] == 900
    assert result["estado"] == "finalizado"
    assert database.match_updates == 1
    assert len(database.statistics) == 1


def test_coach_cannot_register_statistics_for_another_own_selection(
    monkeypatch,
):
    """No puede registrar estadísticas de otra selección propia no participante."""

    database = FakeDatabase()
    patch_database(monkeypatch, database)

    with pytest.raises(HTTPException) as error:
        coach.record_match_result(
            900,
            make_request(101),
            make_coach(),
        )

    assert error.value.status_code == 403
    assert database.match_updates == 0
    assert database.statistics == []


def test_coach_cannot_register_statistics_for_opponent_player(monkeypatch):
    """No puede registrar estadísticas de un jugador del equipo rival."""

    database = FakeDatabase()
    patch_database(monkeypatch, database)

    with pytest.raises(HTTPException) as error:
        coach.record_match_result(
            900,
            make_request(200),
            make_coach(),
        )

    assert error.value.status_code == 403
    assert database.match_updates == 0


def test_coach_cannot_modify_match_without_owned_selection(monkeypatch):
    """No puede modificar un partido sin una selección propia participante."""

    database = FakeDatabase()
    database.match = None
    patch_database(monkeypatch, database)

    with pytest.raises(HTTPException) as error:
        coach.record_match_result(
            900,
            make_request(100),
            make_coach(),
        )

    assert error.value.status_code == 404
    assert database.match_updates == 0
