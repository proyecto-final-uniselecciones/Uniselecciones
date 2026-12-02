"""Gestión de entrenamiento y competencia reservada a entrenadores."""

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, field_validator, model_validator

from uniselecciones_api.core.database import connect_db
from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.schemas.auth import AuthenticatedUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/entrenador", tags=["entrenador"])


class TrainingCreateRequest(BaseModel):
    """Datos para programar una sesión de entrenamiento.

    La instalación se puede indicar de dos maneras: con `id_sede`, cuando la
    institución ya registró sedes, o con `sede`, escribiendo el nombre. La
    segunda vía existe porque una institución recién creada no tiene ninguna
    sede todavía: las sedes solo nacían al programar un partido, así que el
    entrenador se quedaba sin ninguna opción que elegir y no podía guardar.
    """

    id_seleccion: int = Field(gt=0)
    id_sede: int | None = Field(default=None, gt=0)
    sede: str | None = Field(default=None, max_length=160)
    fecha_hora: datetime
    tipo: str = Field(min_length=2, max_length=100)
    duracion_min: int = Field(ge=1, le=600)

    @field_validator("tipo")
    @classmethod
    def normalize_type(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("sede")
    @classmethod
    def normalize_venue(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        return normalized or None

    @model_validator(mode="after")
    def require_venue(self) -> "TrainingCreateRequest":
        if self.id_sede is None and (self.sede is None or len(self.sede) < 2):
            raise ValueError(
                "Indica la instalación: elige una registrada o escribe su nombre."
            )
        return self


class RoutineCreateRequest(BaseModel):
    id_jugador: int = Field(gt=0)
    descripcion: str = Field(min_length=3, max_length=3000)
    carga: int = Field(ge=1, le=10)
    fecha_inicio: date
    fecha_fin: date | None = None


class InjuryCreateRequest(BaseModel):
    id_jugador: int = Field(gt=0)
    tipo: str = Field(min_length=2, max_length=100)
    fecha: date
    dias_baja: int = Field(ge=1, le=365)
    observacion: str | None = Field(default=None, max_length=2000)


class PlayerStatistic(BaseModel):
    id_jugador: int = Field(gt=0)
    metrica: Literal[
        "minutos", "puntos", "rebotes", "asistencias", "robos", "bloqueos", "faltas"
    ]
    valor: Decimal = Field(ge=0, le=999999)


class MatchResultRequest(BaseModel):
    marcador_local: int = Field(ge=0, le=999)
    marcador_visita: int = Field(ge=0, le=999)
    estadisticas: list[PlayerStatistic] = Field(default_factory=list, max_length=250)


class MatchStatisticsRequest(BaseModel):
    estadisticas: list[PlayerStatistic] = Field(min_length=1, max_length=250)


def _coach_user(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthenticatedUser:
    if current_user.rol != "entrenador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación está reservada al entrenador.",
        )
    return current_user


@router.get("/catalogos", summary="Listar recursos de la selección del entrenador")
def coach_catalogs(
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, list[dict[str, object]]]:
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT s.id_seleccion, s.nombre, s.rama::text AS rama, s.activa
                      FROM uniselecciones.seleccion AS s
                     WHERE s.id_entrenador = %s
                     ORDER BY s.rama
                    """,
                    (current_user.id_usuario,),
                )
                selections = cursor.fetchall()
                selection_ids = [row["id_seleccion"] for row in selections]
                if not selection_ids:
                    return {
                        "selecciones": [],
                        "jugadores": [],
                        "sedes": [],
                        "partidos": [],
                    }

                cursor.execute(
                    """
                    SELECT j.id_jugador, j.id_seleccion, j.nombre, j.numero,
                           j.posicion::text AS posicion, j.disponible,
                           j.estado::text AS estado
                      FROM uniselecciones.jugador AS j
                     WHERE j.id_seleccion = ANY(%s::bigint[])
                     ORDER BY j.numero
                    """,
                    (selection_ids,),
                )
                players = cursor.fetchall()
                cursor.execute(
                    """
                    SELECT sd.id_sede, sd.nombre, sd.tipo
                      FROM uniselecciones.sede AS sd
                     WHERE sd.id_univ = %s
                     ORDER BY sd.nombre
                    """,
                    (current_user.id_univ,),
                )
                venues = cursor.fetchall()
                cursor.execute(
                    """
                    SELECT p.id_partido, p.id_sel_local, p.id_sel_visita,
                           p.id_seleccion_calendario,
                           p.marcador_local, p.marcador_visita,
                           p.fecha_hora, p.estado::text AS estado,
                           t.nombre AS torneo,
                           COALESCE(NULLIF(p.nombre_local, ''), sl.nombre)
                               AS seleccion_local,
                           COALESCE(NULLIF(p.nombre_visitante, ''),
                                    NULLIF(p.nombre_rival, ''), sv.nombre,
                                    'Visitante') AS seleccion_visita
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.torneo AS t ON t.id_torneo = p.id_torneo
                      JOIN uniselecciones.seleccion AS sl
                        ON sl.id_seleccion = p.id_sel_local
                      LEFT JOIN uniselecciones.seleccion AS sv
                        ON sv.id_seleccion = p.id_sel_visita
                     WHERE p.id_seleccion_calendario = ANY(%s::bigint[])
                     ORDER BY p.fecha_hora DESC
                    """,
                    (selection_ids,),
                )
                matches = cursor.fetchall()
    except psycopg.Error:
        logger.exception("No se pudieron consultar los catálogos del entrenador.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudieron cargar los recursos de la selección.",
        ) from None
    return {
        "selecciones": selections,
        "jugadores": players,
        "sedes": venues,
        "partidos": matches,
    }


@router.post("/entrenamientos", status_code=status.HTTP_201_CREATED)
def create_training(
    request: TrainingCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, object]:
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT id_seleccion
                      FROM uniselecciones.seleccion
                     WHERE id_seleccion = %s AND id_entrenador = %s AND activa
                    """,
                    (request.id_seleccion, current_user.id_usuario),
                )
                if cursor.fetchone() is None:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="No puedes programar sesiones para otra selección.",
                    )
                if request.id_sede is not None:
                    cursor.execute(
                        """
                        SELECT id_sede
                          FROM uniselecciones.sede
                         WHERE id_sede = %s AND id_univ = %s
                        """,
                        (request.id_sede, current_user.id_univ),
                    )
                    if cursor.fetchone() is None:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Selecciona una sede de tu universidad.",
                        )
                    venue_id = request.id_sede
                else:
                    # Mismo alta de sede que usa la institución al programar un
                    # partido: si ya existe una con ese nombre se reutiliza, así
                    # que escribir el mismo lugar dos veces no la duplica.
                    cursor.execute(
                        """
                        INSERT INTO uniselecciones.sede (id_univ, nombre, tipo)
                        VALUES (%s, %s, 'Instalación deportiva')
                        ON CONFLICT (id_univ, nombre)
                        DO UPDATE SET nombre = EXCLUDED.nombre
                        RETURNING id_sede
                        """,
                        (current_user.id_univ, request.sede),
                    )
                    venue_id = cursor.fetchone()["id_sede"]
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.entrenamiento (
                        id_seleccion, id_sede, fecha_hora, tipo, duracion_min
                    ) VALUES (%s, %s, %s, %s, %s)
                    RETURNING id_entrenamiento, id_seleccion, id_sede,
                              fecha_hora, tipo, duracion_min
                    """,
                    (
                        request.id_seleccion,
                        venue_id,
                        request.fecha_hora,
                        request.tipo,
                        request.duracion_min,
                    ),
                )
                training = cursor.fetchone()
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudo crear el entrenamiento.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo programar el entrenamiento.",
        ) from None
    return training


@router.post("/rutinas", status_code=status.HTTP_201_CREATED)
def create_routine(
    request: RoutineCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, object]:
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.rutina (
                        id_jugador, descripcion, carga, fecha_inicio, fecha_fin
                    )
                    SELECT j.id_jugador, %s, %s, %s, %s
                      FROM uniselecciones.jugador AS j
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = j.id_seleccion
                     WHERE j.id_jugador = %s
                       AND j.estado = 'activo'
                       AND s.id_entrenador = %s
                       AND s.activa = true
                    RETURNING id_rutina, id_jugador, descripcion, carga,
                              fecha_inicio, fecha_fin
                    """,
                    (
                        request.descripcion.strip(),
                        request.carga,
                        request.fecha_inicio,
                        request.fecha_fin,
                        request.id_jugador,
                        current_user.id_usuario,
                    ),
                )
                routine = cursor.fetchone()
    except psycopg.Error:
        logger.exception("No se pudo asignar la rutina.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo asignar la rutina.",
        ) from None
    if routine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El jugador no pertenece a una selección activa del entrenador.",
        )
    return routine


@router.post("/lesiones", status_code=status.HTTP_201_CREATED)
def create_injury(
    request: InjuryCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, object]:
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.lesion (
                        id_jugador, tipo, fecha, dias_baja, observacion_cif
                    )
                    SELECT j.id_jugador, uniselecciones.fn_cifrar(%s), %s, %s,
                   uniselecciones.fn_cifrar(%s)
                      FROM uniselecciones.jugador AS j
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = j.id_seleccion
                     WHERE j.id_jugador = %s
                       AND j.estado = 'activo'
                       AND s.id_entrenador = %s
                       AND s.activa = true
                    RETURNING id_lesion, id_jugador,
                      uniselecciones.fn_descifrar(tipo) AS tipo,
                      fecha, dias_baja, estado::text AS estado
                    """,
                    (
                        request.tipo.strip(),
                        request.fecha,
                        request.dias_baja,
                        request.observacion,
                        request.id_jugador,
                        current_user.id_usuario,
                    ),
                )
                injury = cursor.fetchone()
    except psycopg.Error:
        logger.exception("No se pudo registrar la lesión.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo registrar la lesión.",
        ) from None
    if injury is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El jugador no pertenece a una selección activa del entrenador.",
        )
    return injury


@router.patch("/lesiones/{injury_id}/recuperacion")
def recover_injury(
    injury_id: int,
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, object]:
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    UPDATE uniselecciones.lesion AS l
                       SET estado = 'recuperada'
                      FROM uniselecciones.jugador AS j,
                           uniselecciones.seleccion AS s
                     WHERE l.id_lesion = %s
                       AND j.id_jugador = l.id_jugador
                       AND s.id_seleccion = j.id_seleccion
                       AND s.id_entrenador = %s
                    RETURNING l.id_lesion, l.id_jugador, l.estado::text AS estado
                    """,
                    (injury_id, current_user.id_usuario),
                )
                injury = cursor.fetchone()
    except psycopg.Error:
        logger.exception("No se pudo registrar la recuperación.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo actualizar la lesión.",
        ) from None
    if injury is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró esa lesión en la selección del entrenador.",
        )
    return injury


@router.put("/partidos/{match_id}/resultado")
def record_match_result(
    match_id: int,
    request: MatchResultRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, object]:
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT p.id_partido, p.id_seleccion_calendario
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_entrenador = %s
                     WHERE p.id_partido = %s
                       AND s.id_seleccion = p.id_seleccion_calendario
                     LIMIT 1
                    """,
                    (current_user.id_usuario, match_id),
                )
                match = cursor.fetchone()
                if match is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=(
                            "El partido no pertenece a una selección del entrenador."
                        ),
                    )
                cursor.execute(
                    """
                    SELECT j.id_jugador
                      FROM uniselecciones.jugador AS j
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = j.id_seleccion
                     WHERE s.id_entrenador = %s
                       AND s.id_seleccion = %s
                    """,
                    (
                        current_user.id_usuario,
                        match["id_seleccion_calendario"],
                    ),
                )
                owned_player_ids = {row["id_jugador"] for row in cursor.fetchall()}
                if any(
                    stat.id_jugador not in owned_player_ids
                    for stat in request.estadisticas
                ):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo puedes capturar estadísticas de tus jugadores.",
                    )

                cursor.execute(
                    """
                    UPDATE uniselecciones.partido
                       SET marcador_local = %s,
                           marcador_visita = %s,
                           estado = 'finalizado'
                     WHERE id_partido = %s
                    RETURNING id_partido, id_sel_local, id_sel_visita,
                              marcador_local, marcador_visita,
                              estado::text AS estado
                    """,
                    (request.marcador_local, request.marcador_visita, match_id),
                )
                result = cursor.fetchone()
                for statistic in request.estadisticas:
                    cursor.execute(
                        """
                        INSERT INTO uniselecciones.estadistica (
                            id_partido, id_jugador, metrica, valor
                        ) VALUES (%s, %s, %s::uniselecciones.metrica_estadistica, %s)
                        ON CONFLICT (id_partido, id_jugador, metrica)
                        DO UPDATE SET valor = EXCLUDED.valor
                        """,
                        (
                            match_id,
                            statistic.id_jugador,
                            statistic.metrica,
                            statistic.valor,
                        ),
                    )
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudo guardar el resultado del partido.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar el resultado y las estadísticas.",
        ) from None
    return result


@router.put("/partidos/{match_id}/estadisticas")
def record_match_statistics(
    match_id: int,
    request: MatchStatisticsRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_coach_user)],
) -> dict[str, object]:
    """Guarda estadísticas sin alterar el marcador registrado por la institución."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT p.id_partido, p.id_seleccion_calendario,
                           p.estado::text AS estado
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_entrenador = %s
                     WHERE p.id_partido = %s
                       AND s.id_seleccion = p.id_seleccion_calendario
                     LIMIT 1
                    """,
                    (current_user.id_usuario, match_id),
                )
                match = cursor.fetchone()
                if match is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=(
                            "El partido no pertenece a una selección del entrenador."
                        ),
                    )
                if match["estado"] != "finalizado":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "Las estadísticas se registran después de "
                            "finalizar el partido."
                        ),
                    )

                cursor.execute(
                    """
                    SELECT j.id_jugador
                      FROM uniselecciones.jugador AS j
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = j.id_seleccion
                     WHERE s.id_entrenador = %s
                       AND s.id_seleccion = %s
                    """,
                    (
                        current_user.id_usuario,
                        match["id_seleccion_calendario"],
                    ),
                )
                owned_player_ids = {row["id_jugador"] for row in cursor.fetchall()}
                if any(
                    stat.id_jugador not in owned_player_ids
                    for stat in request.estadisticas
                ):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo puedes capturar estadísticas de tus jugadores.",
                    )

                for statistic in request.estadisticas:
                    cursor.execute(
                        """
                        INSERT INTO uniselecciones.estadistica (
                            id_partido, id_jugador, metrica, valor
                        ) VALUES (%s, %s, %s::uniselecciones.metrica_estadistica, %s)
                        ON CONFLICT (id_partido, id_jugador, metrica)
                        DO UPDATE SET valor = EXCLUDED.valor
                        """,
                        (
                            match_id,
                            statistic.id_jugador,
                            statistic.metrica,
                            statistic.valor,
                        ),
                    )
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudieron guardar las estadísticas del partido.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudieron guardar las estadísticas del partido.",
        ) from None
    return {
        "id_partido": match_id,
        "estadisticas_registradas": len(request.estadisticas),
    }
