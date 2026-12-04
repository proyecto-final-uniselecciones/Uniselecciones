"""Resumen de trabajo separado por el rol del usuario autenticado."""

import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, status
from psycopg.rows import dict_row

from uniselecciones_api.core.database import connect_db
from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.schemas.auth import AuthenticatedUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/workspace", tags=["paneles por rol"])


@router.get("", summary="Cargar el panel correspondiente al rol")
def get_workspace(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> dict[str, object]:
    """Devuelve datos deportivos permitidos para institución, coach o jugador."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                if current_user.rol == "institucion":
                    cursor.execute(
                        """
                        SELECT s.id_seleccion, s.nombre, s.rama::text AS rama,
                               s.activa, c.nombre_completo AS entrenador
                          FROM uniselecciones.seleccion AS s
                          JOIN uniselecciones.usuario AS c
                            ON c.id_usuario = s.id_entrenador
                         WHERE s.id_univ = %s
                         ORDER BY s.rama
                        """,
                        (current_user.id_univ,),
                    )
                elif current_user.rol == "entrenador":
                    cursor.execute(
                        """
                        SELECT s.id_seleccion, s.nombre, s.rama::text AS rama,
                               s.activa, c.nombre_completo AS entrenador
                          FROM uniselecciones.seleccion AS s
                          JOIN uniselecciones.usuario AS c
                            ON c.id_usuario = s.id_entrenador
                         WHERE s.id_entrenador = %s
                         ORDER BY s.rama
                        """,
                        (current_user.id_usuario,),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT s.id_seleccion, s.nombre, s.rama::text AS rama,
                               s.activa, c.nombre_completo AS entrenador
                          FROM uniselecciones.jugador AS j
                          JOIN uniselecciones.seleccion AS s
                            ON s.id_seleccion = j.id_seleccion
                          JOIN uniselecciones.usuario AS c
                            ON c.id_usuario = s.id_entrenador
                         WHERE j.id_usuario = %s
                        """,
                        (current_user.id_usuario,),
                    )
                selections = cursor.fetchall()
                selection_ids = [row["id_seleccion"] for row in selections]

                if not selection_ids:
                    return _empty_workspace(current_user, selections)

                only_player_id = (
                    current_user.id_usuario if current_user.rol == "jugador" else None
                )
                cursor.execute(
                    """
                    SELECT j.id_jugador, j.id_seleccion, j.id_usuario, j.nombre,
                           j.posicion::text AS posicion, j.numero,
                           j.estado::text AS estado, j.disponible, u.correo,
                           uniselecciones.fn_descifrar(j.matricula_cif) AS matricula,
                           uniselecciones.fn_descifrar(j.fecha_nac_cif)
                               AS fecha_nacimiento,
                           uniselecciones.fn_descifrar(j.telefono_cif) AS telefono,
                           uniselecciones.fn_descifrar(j.contacto_emergencia_cif)
                               AS contacto_emergencia,
                           uniselecciones.fn_descifrar(j.tipo_sangre_cif)
                               AS tipo_sangre,
                           uniselecciones.fn_descifrar(j.alergias_cif) AS alergias
                      FROM uniselecciones.jugador AS j
                      LEFT JOIN uniselecciones.usuario AS u
                        ON u.id_usuario = j.id_usuario
                     WHERE j.id_seleccion = ANY(%s::bigint[])
                       AND (%s::bigint IS NULL OR j.id_usuario = %s)
                     ORDER BY j.numero, j.nombre
                    """,
                    (selection_ids, only_player_id, only_player_id),
                )
                players = cursor.fetchall()
                player_ids = [row["id_jugador"] for row in players]

                cursor.execute(
                    """
                    SELECT e.id_entrenamiento, e.id_seleccion, e.fecha_hora,
                           e.tipo, e.duracion_min, s.nombre AS seleccion,
                           sd.nombre AS sede
                      FROM uniselecciones.entrenamiento AS e
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = e.id_seleccion
                      JOIN uniselecciones.sede AS sd
                        ON sd.id_sede = e.id_sede
                     WHERE e.id_seleccion = ANY(%s::bigint[])
                       AND e.fecha_hora >= timezone(
                           'America/Mexico_City', CURRENT_TIMESTAMP
                       )
                     ORDER BY e.fecha_hora
                     LIMIT 30
                    """,
                    (selection_ids,),
                )
                trainings = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT p.id_partido, p.id_torneo, t.nombre AS torneo,
                           t.temporada, p.id_sel_local, p.id_sel_visita,
                           p.id_seleccion_calendario,
                           COALESCE(NULLIF(p.nombre_local, ''), sl.nombre)
                               AS seleccion_local,
                           COALESCE(NULLIF(p.nombre_visitante, ''),
                                    NULLIF(p.nombre_rival, ''), sv.nombre,
                                    'Visitante') AS seleccion_visita,
                           p.fecha_hora, sd.nombre AS sede,
                           p.marcador_local, p.marcador_visita,
                           p.estado::text AS estado
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.torneo AS t
                        ON t.id_torneo = p.id_torneo
                      JOIN uniselecciones.seleccion AS sl
                        ON sl.id_seleccion = p.id_sel_local
                      LEFT JOIN uniselecciones.seleccion AS sv
                        ON sv.id_seleccion = p.id_sel_visita
                      JOIN uniselecciones.sede AS sd
                        ON sd.id_sede = p.id_sede
                     WHERE p.id_seleccion_calendario = ANY(%s::bigint[])
                     ORDER BY p.fecha_hora DESC
                     LIMIT 30
                    """,
                    (selection_ids,),
                )
                matches = cursor.fetchall()

                if player_ids:
                    cursor.execute(
                        """
                        SELECT l.id_lesion, l.id_jugador, j.nombre AS jugador,
                               uniselecciones.fn_descifrar(l.tipo) AS tipo,
                               l.fecha, l.dias_baja,
                               GREATEST(l.fecha + l.dias_baja - CURRENT_DATE, 0)
                                   AS dias_restantes,
                               l.estado::text AS estado,
                               uniselecciones.fn_descifrar(l.observacion_cif)
                                   AS observacion
                          FROM uniselecciones.lesion AS l
                          JOIN uniselecciones.jugador AS j
                            ON j.id_jugador = l.id_jugador
                         WHERE l.id_jugador = ANY(%s::bigint[])
                           AND l.estado = 'activa'
                         ORDER BY l.fecha DESC
                        """,
                        (player_ids,),
                    )
                    injuries = cursor.fetchall()

                    cursor.execute(
                        """
                        SELECT r.id_rutina, r.id_jugador, j.nombre AS jugador,
                               r.descripcion, r.carga, r.fecha_inicio, r.fecha_fin
                          FROM uniselecciones.rutina AS r
                          JOIN uniselecciones.jugador AS j
                            ON j.id_jugador = r.id_jugador
                         WHERE r.id_jugador = ANY(%s::bigint[])
                           AND (r.fecha_fin IS NULL OR r.fecha_fin >= CURRENT_DATE)
                         ORDER BY r.fecha_inicio DESC
                         LIMIT 50
                        """,
                        (player_ids,),
                    )
                    routines = cursor.fetchall()

                    cursor.execute(
                        """
                        SELECT e.id_jugador, j.nombre AS jugador,
                               e.metrica::text AS metrica,
                               SUM(e.valor)::numeric(10, 2) AS total
                          FROM uniselecciones.estadistica AS e
                          JOIN uniselecciones.jugador AS j
                            ON j.id_jugador = e.id_jugador
                         WHERE e.id_jugador = ANY(%s::bigint[])
                         GROUP BY e.id_jugador, j.nombre, e.metrica
                         ORDER BY j.nombre, e.metrica
                        """,
                        (player_ids,),
                    )
                    statistics = cursor.fetchall()
                else:
                    injuries, routines, statistics = [], [], []

    except psycopg.Error:
        logger.exception("No se pudo consultar el panel por rol.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudieron cargar los datos del equipo.",
        ) from None

    return {
        "rol": current_user.rol,
        "usuario": {
            "id_usuario": current_user.id_usuario,
            "nombre_completo": current_user.nombre_completo,
            "correo": current_user.correo,
            "universidad": current_user.universidad,
        },
        "selecciones": selections,
        "jugadores": players,
        "entrenamientos": trainings,
        "partidos": matches,
        "lesiones": injuries,
        "rutinas": routines,
        "estadisticas": statistics,
    }


@router.get(
    "/partidos/{match_id}",
    summary="Consultar resultado y estadísticas de un partido",
)
def get_match_detail(
    match_id: Annotated[int, Path(gt=0)],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> dict[str, object]:
    """Devuelve el detalle de un partido visible para el rol autenticado."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                if current_user.rol == "institucion":
                    cursor.execute(
                        """
                        SELECT id_seleccion
                          FROM uniselecciones.seleccion
                         WHERE id_univ = %s
                         ORDER BY id_seleccion
                        """,
                        (current_user.id_univ,),
                    )
                elif current_user.rol == "entrenador":
                    cursor.execute(
                        """
                        SELECT id_seleccion
                          FROM uniselecciones.seleccion
                         WHERE id_entrenador = %s
                         ORDER BY id_seleccion
                        """,
                        (current_user.id_usuario,),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT id_seleccion
                          FROM uniselecciones.jugador
                         WHERE id_usuario = %s
                        """,
                        (current_user.id_usuario,),
                    )

                selection_ids = [row["id_seleccion"] for row in cursor.fetchall()]
                if not selection_ids:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="No se encontró el partido solicitado.",
                    )

                cursor.execute(
                    """
                    SELECT p.id_partido, p.id_torneo, t.nombre AS torneo,
                           t.temporada, p.id_sel_local, p.id_sel_visita,
                           p.id_seleccion_calendario,
                           COALESCE(NULLIF(p.nombre_local, ''), sl.nombre)
                               AS seleccion_local,
                           COALESCE(NULLIF(p.nombre_visitante, ''),
                                    NULLIF(p.nombre_rival, ''), sv.nombre,
                                    'Visitante') AS seleccion_visita,
                           p.fecha_hora, sd.nombre AS sede,
                           p.marcador_local, p.marcador_visita,
                           p.estado::text AS estado
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.torneo AS t
                        ON t.id_torneo = p.id_torneo
                      JOIN uniselecciones.seleccion AS sl
                        ON sl.id_seleccion = p.id_sel_local
                      LEFT JOIN uniselecciones.seleccion AS sv
                        ON sv.id_seleccion = p.id_sel_visita
                      JOIN uniselecciones.sede AS sd
                        ON sd.id_sede = p.id_sede
                     WHERE p.id_partido = %s
                       AND p.id_seleccion_calendario = ANY(%s::bigint[])
                    """,
                    (match_id, selection_ids),
                )
                match = cursor.fetchone()
                if match is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="No se encontró el partido solicitado.",
                    )

                player_user_id = (
                    current_user.id_usuario if current_user.rol == "jugador" else None
                )
                cursor.execute(
                    """
                    SELECT id_jugador
                      FROM uniselecciones.jugador
                     WHERE id_seleccion = ANY(%s::bigint[])
                       AND (%s::bigint IS NULL OR id_usuario = %s)
                     ORDER BY numero, nombre
                    """,
                    (selection_ids, player_user_id, player_user_id),
                )
                player_ids = [row["id_jugador"] for row in cursor.fetchall()]

                if player_ids:
                    cursor.execute(
                        """
                        SELECT e.id_jugador, j.nombre AS jugador,
                               e.metrica::text AS metrica, e.valor
                          FROM uniselecciones.estadistica AS e
                          JOIN uniselecciones.jugador AS j
                            ON j.id_jugador = e.id_jugador
                         WHERE e.id_partido = %s
                           AND e.id_jugador = ANY(%s::bigint[])
                         ORDER BY j.numero, j.nombre, e.metrica
                        """,
                        (match_id, player_ids),
                    )
                    statistics = cursor.fetchall()
                else:
                    statistics = []

    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudo consultar el detalle del partido.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo cargar el detalle del partido.",
        ) from None

    return {**match, "estadisticas": statistics}


def _empty_workspace(
    current_user: AuthenticatedUser,
    selections: list[dict[str, object]],
) -> dict[str, object]:
    return {
        "rol": current_user.rol,
        "usuario": {
            "id_usuario": current_user.id_usuario,
            "nombre_completo": current_user.nombre_completo,
            "correo": current_user.correo,
            "universidad": current_user.universidad,
        },
        "selecciones": selections,
        "jugadores": [],
        "entrenamientos": [],
        "partidos": [],
        "lesiones": [],
        "rutinas": [],
        "estadisticas": [],
    }
