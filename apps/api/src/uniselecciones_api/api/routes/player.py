"""Acciones de autoservicio exclusivas del jugador."""

import logging
from datetime import timedelta
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.rows import dict_row

from uniselecciones_api.core.database import connect_db
from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.schemas.auth import AuthenticatedUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jugador", tags=["jugador"])


def _player_user(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthenticatedUser:
    if current_user.rol != "jugador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación está reservada al jugador.",
        )
    return current_user


@router.post(
    "/entrenamientos/{training_id}/checkin", status_code=status.HTTP_201_CREATED
)
def check_in_training(
    training_id: int,
    current_user: Annotated[AuthenticatedUser, Depends(_player_user)],
) -> dict[str, object]:
    """Registra asistencia propia; el coach puede ajustar la tardanza después."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT j.id_jugador, e.fecha_hora, e.duracion_min,
                           timezone('America/Mexico_City', CURRENT_TIMESTAMP) AS ahora
                      FROM uniselecciones.jugador AS j
                      JOIN uniselecciones.entrenamiento AS e
                        ON e.id_seleccion = j.id_seleccion
                     WHERE j.id_usuario = %s
                       AND e.id_entrenamiento = %s
                       AND j.estado = 'activo'
                    """,
                    (current_user.id_usuario, training_id),
                )
                attendance = cursor.fetchone()
                if attendance is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="No se encontró un entrenamiento de tu selección.",
                    )

                starts_at = attendance["fecha_hora"]
                ends_at = starts_at + timedelta(minutes=attendance["duracion_min"])
                now_local = attendance["ahora"]
                if now_local < starts_at - timedelta(minutes=30) or now_local > ends_at:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "El check-in está disponible 30 minutos antes y "
                            "durante el entrenamiento."
                        ),
                    )

                state = (
                    "presente"
                    if now_local <= starts_at + timedelta(minutes=10)
                    else "tarde"
                )
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.checkin (
                        id_entrenamiento, id_jugador, estado
                    ) VALUES (%s, %s, %s::uniselecciones.estado_checkin)
                    ON CONFLICT (id_entrenamiento, id_jugador)
                    DO UPDATE SET hora_registro = CURRENT_TIMESTAMP,
                                  estado = EXCLUDED.estado
                    RETURNING id_entrenamiento, id_jugador,
                              hora_registro, estado::text AS estado
                    """,
                    (training_id, attendance["id_jugador"], state),
                )
                result = cursor.fetchone()
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudo registrar la asistencia del jugador.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo registrar tu check-in.",
        ) from None
    return result
