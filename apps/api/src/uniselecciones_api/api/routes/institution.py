"""Operaciones reservadas para la institución propietaria de los equipos."""

import logging
import re
import secrets
from datetime import date, datetime
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, field_validator, model_validator

from uniselecciones_api.core.database import connect_db
from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.core.institution_analytics import (
    build_institution_analytics,
)
from uniselecciones_api.core.mailer import (
    EmailDeliveryError,
    send_temporary_access_email,
)
from uniselecciones_api.core.security import hash_password
from uniselecciones_api.schemas.auth import AuthenticatedUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/institucion", tags=["institucion"])
_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_UAA_STUDENT_EMAIL = re.compile(r"^al\d{6}@edu\.uaa\.mx$", re.IGNORECASE)


class CoachSelectionRequest(BaseModel):
    """Crea una cuenta de entrenador y su selección en una operación."""

    nombre_completo: str = Field(min_length=3, max_length=160)
    correo: str = Field(min_length=3, max_length=254)
    nombre_seleccion: str = Field(min_length=2, max_length=120)
    rama: Literal["M", "F"]

    @field_validator("nombre_completo", "nombre_seleccion")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("El texto es demasiado corto.")
        return normalized

    @field_validator("correo")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not _EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Escribe un correo válido.")
        return email


class PlayerCreateRequest(BaseModel):
    """Crea la cuenta y ficha deportiva de un jugador."""

    id_seleccion: int = Field(gt=0)
    nombre_completo: str = Field(min_length=3, max_length=160)
    correo: str = Field(min_length=3, max_length=254)
    numero: int = Field(ge=0, le=99)
    posicion: Literal["base", "escolta", "alero", "ala_pivot", "pivot"]
    matricula: str = Field(min_length=2, max_length=80)
    fecha_nacimiento: date | None = None
    telefono: str | None = Field(default=None, max_length=40)
    contacto_emergencia: str | None = Field(default=None, max_length=160)
    tipo_sangre: str | None = Field(default=None, max_length=8)
    alergias: str | None = Field(default=None, max_length=1000)

    @field_validator("nombre_completo")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = " ".join(value.split())
        if len(name) < 3:
            raise ValueError("Escribe el nombre completo del jugador.")
        return name

    @field_validator("correo")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not _EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Escribe un correo válido.")
        return email

    @field_validator("matricula")
    @classmethod
    def normalize_student_id(cls, value: str) -> str:
        return value.strip()


class AccountStatusRequest(BaseModel):
    activo: bool


class MatchCreateRequest(BaseModel):
    """Registra un partido programado o un resultado histórico."""

    id_seleccion: int = Field(gt=0)
    equipo_local: str = Field(min_length=2, max_length=120)
    equipo_visitante: str = Field(min_length=2, max_length=120)
    fecha_hora: datetime
    lugar: str = Field(min_length=2, max_length=160)
    estado: Literal["programado", "finalizado"] = "programado"
    marcador_local: int | None = Field(default=None, ge=0, le=999)
    marcador_visita: int | None = Field(default=None, ge=0, le=999)

    @field_validator("equipo_local", "equipo_visitante", "lugar")
    @classmethod
    def normalize_match_text(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Escribe al menos dos caracteres.")
        return normalized

    @model_validator(mode="after")
    def validate_result(self) -> "MatchCreateRequest":
        if self.equipo_local.casefold() == self.equipo_visitante.casefold():
            raise ValueError("El equipo local y el visitante deben ser distintos.")
        has_score = self.marcador_local is not None and self.marcador_visita is not None
        if self.estado == "finalizado" and not has_score:
            raise ValueError("Un partido finalizado requiere ambos marcadores.")
        if self.estado == "programado" and (
            self.marcador_local is not None or self.marcador_visita is not None
        ):
            raise ValueError("Un partido programado no debe incluir marcador.")
        if self.fecha_hora.tzinfo is not None:
            raise ValueError(
                "La fecha y hora deben usar la hora local sin zona horaria."
            )
        if self.estado == "finalizado" and self.fecha_hora > datetime.now():
            raise ValueError("Un partido finalizado no puede tener fecha futura.")
        return self


class MatchScoreRequest(BaseModel):
    marcador_local: int = Field(ge=0, le=999)
    marcador_visita: int = Field(ge=0, le=999)


def _institution_user(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthenticatedUser:
    if current_user.rol != "institucion":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación está reservada a la institución.",
        )
    return current_user


def _temporary_password() -> str:
    """Clave aleatoria de un solo uso para el correo de alta/restablecimiento."""
    return secrets.token_urlsafe(12)


@router.get("/gestion", summary="Consultar equipos y cuentas de la institución")
def institution_management(
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, list[dict[str, object]]]:
    """Lista selecciones, entrenadores y jugadores sin revelar datos médicos."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT s.id_seleccion, s.nombre, s.rama::text AS rama, s.activa,
                           c.id_usuario AS id_entrenador,
                           c.nombre_completo AS entrenador,
                           COUNT(j.id_jugador)::int AS jugadores
                      FROM uniselecciones.seleccion AS s
                      JOIN uniselecciones.usuario AS c
                        ON c.id_usuario = s.id_entrenador
                      LEFT JOIN uniselecciones.jugador AS j
                        ON j.id_seleccion = s.id_seleccion
                       AND j.estado = 'activo'
                     WHERE s.id_univ = %s
                     GROUP BY s.id_seleccion, c.id_usuario
                     ORDER BY s.rama, s.nombre
                    """,
                    (current_user.id_univ,),
                )
                selections = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT id_usuario, nombre_completo, correo, rol::text AS rol,
                           activo, requiere_cambio_clave
                      FROM uniselecciones.usuario
                     WHERE id_univ = %s AND rol <> 'institucion'
                     ORDER BY rol, nombre_completo
                    """,
                    (current_user.id_univ,),
                )
                accounts = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT p.id_partido, p.fecha_hora, p.estado::text AS estado,
                           p.marcador_local, p.marcador_visita,
                           p.id_seleccion_calendario,
                           sc.nombre AS seleccion_calendario,
                           COALESCE(NULLIF(p.nombre_local, ''), sl.nombre)
                               AS seleccion_local,
                           COALESCE(NULLIF(p.nombre_visitante, ''),
                                    NULLIF(p.nombre_rival, ''), sv.nombre,
                                    'Visitante') AS seleccion_visita,
                           t.nombre AS torneo, sd.nombre AS sede
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.seleccion AS sc
                        ON sc.id_seleccion = p.id_seleccion_calendario
                      JOIN uniselecciones.seleccion AS sl
                        ON sl.id_seleccion = p.id_sel_local
                      LEFT JOIN uniselecciones.seleccion AS sv
                        ON sv.id_seleccion = p.id_sel_visita
                      JOIN uniselecciones.torneo AS t
                        ON t.id_torneo = p.id_torneo
                      JOIN uniselecciones.sede AS sd
                        ON sd.id_sede = p.id_sede
                     WHERE sc.id_univ = %s
                     ORDER BY p.fecha_hora DESC
                    """,
                    (current_user.id_univ,),
                )
                matches = cursor.fetchall()
    except psycopg.Error:
        logger.exception("No se pudo consultar la administración institucional.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo cargar la información de la institución.",
        ) from None

    return {"selecciones": selections, "cuentas": accounts, "partidos": matches}


@router.get(
    "/analitica",
    summary="Generar gráficas deportivas con datos de la institución",
    responses={
        403: {"description": "Solo una institución puede ver estas gráficas."},
        503: {"description": "No se pudieron cargar las selecciones."},
    },
)
def institution_analytics(
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, object]:
    """Grafica estadísticas y resultados guardados por las selecciones propias."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT id_seleccion, nombre, rama::text AS rama
                      FROM uniselecciones.seleccion
                     WHERE id_univ = %s
                     ORDER BY rama, nombre
                    """,
                    (current_user.id_univ,),
                )
                selections = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT s.id_seleccion, j.id_jugador, j.nombre AS jugador,
                           e.metrica::text AS metrica,
                           SUM(e.valor)::float AS total
                      FROM uniselecciones.estadistica AS e
                      JOIN uniselecciones.partido AS p
                        ON p.id_partido = e.id_partido
                      JOIN uniselecciones.jugador AS j
                        ON j.id_jugador = e.id_jugador
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = j.id_seleccion
                     WHERE s.id_univ = %s
                       AND p.estado = 'finalizado'
                     GROUP BY s.id_seleccion, j.id_jugador, j.nombre, e.metrica
                     ORDER BY s.id_seleccion, j.nombre, e.metrica
                    """,
                    (current_user.id_univ,),
                )
                statistics = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT s.id_seleccion, s.nombre,
                           COUNT(p.id_partido) FILTER (
                               WHERE (lado.lado_seleccion = 'local'
                                      AND p.marcador_local > p.marcador_visita)
                                  OR (lado.lado_seleccion = 'visitante'
                                      AND p.marcador_visita > p.marcador_local)
                           )::int AS ganados,
                           COUNT(p.id_partido) FILTER (
                               WHERE (lado.lado_seleccion = 'local'
                                      AND p.marcador_local < p.marcador_visita)
                                  OR (lado.lado_seleccion = 'visitante'
                                      AND p.marcador_visita < p.marcador_local)
                           )::int AS perdidos
                      FROM uniselecciones.seleccion AS s
                      LEFT JOIN uniselecciones.partido AS p
                        ON p.id_seleccion_calendario = s.id_seleccion
                       AND p.estado = 'finalizado'
                       AND p.marcador_local IS NOT NULL
                       AND p.marcador_visita IS NOT NULL
                      LEFT JOIN uniselecciones.seleccion AS sl
                        ON sl.id_seleccion = p.id_sel_local
                      LEFT JOIN uniselecciones.seleccion AS sv
                        ON sv.id_seleccion = p.id_sel_visita
                      LEFT JOIN LATERAL (
                          SELECT CASE
                              WHEN lower(btrim(COALESCE(
                                       NULLIF(p.nombre_local, ''), sl.nombre
                                   ))) = lower(btrim(s.nombre))
                                  THEN 'local'
                              WHEN lower(btrim(COALESCE(
                                       NULLIF(p.nombre_visitante, ''),
                                       NULLIF(p.nombre_rival, ''), sv.nombre,
                                       'Visitante'
                                   ))) = lower(btrim(s.nombre))
                                  THEN 'visitante'
                              WHEN p.id_sel_local = s.id_seleccion
                                  THEN 'local'
                              WHEN p.id_sel_visita = s.id_seleccion
                                  THEN 'visitante'
                          END AS lado_seleccion
                      ) AS lado ON TRUE
                     WHERE s.id_univ = %s
                     GROUP BY s.id_seleccion, s.nombre
                     ORDER BY s.rama, s.nombre
                    """,
                    (current_user.id_univ,),
                )
                match_results = cursor.fetchall()
    except psycopg.Error:
        logger.exception("No se pudieron cargar las selecciones para analítica.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudieron cargar las selecciones para las gráficas.",
        ) from None

    try:
        return build_institution_analytics(selections, statistics, match_results)
    except Exception:
        logger.exception("No se pudo generar la analítica institucional.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudieron generar las gráficas institucionales.",
        ) from None


@router.post(
    "/partidos",
    status_code=status.HTTP_201_CREATED,
    summary="Registrar dos equipos en el calendario de una selección",
    responses={
        403: {"description": "Solo la institución puede programar partidos."},
        409: {"description": "La selección ya tiene partido o la sede está ocupada."},
        422: {"description": "La selección no pertenece a la institución."},
        503: {"description": "No se pudo guardar el partido."},
    },
)
def create_match(
    request: MatchCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, object]:
    """Registra equipos local/visitante en el calendario de una selección."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT id_seleccion
                      FROM uniselecciones.seleccion
                     WHERE id_seleccion = %s
                       AND id_univ = %s
                       AND activa = true
                    """,
                    (request.id_seleccion, current_user.id_univ),
                )
                if cursor.fetchone() is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="Selecciona una selección activa de tu institución.",
                    )

                tournament_name = "Calendario institucional"
                season = str(request.fecha_hora.year)
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.torneo (
                        nombre, temporada, fecha_inicio, fecha_fin, estado
                    ) VALUES (%s, %s, %s, %s, 'activo')
                    ON CONFLICT (nombre, temporada)
                    DO UPDATE SET nombre = EXCLUDED.nombre
                    RETURNING id_torneo
                    """,
                    (
                        tournament_name,
                        season,
                        date(request.fecha_hora.year, 1, 1),
                        date(request.fecha_hora.year, 12, 31),
                    ),
                )
                tournament_id = cursor.fetchone()["id_torneo"]

                cursor.execute(
                    """
                    INSERT INTO uniselecciones.sede (id_univ, nombre, tipo)
                    VALUES (%s, %s, 'Instalación deportiva')
                    ON CONFLICT (id_univ, nombre)
                    DO UPDATE SET nombre = EXCLUDED.nombre
                    RETURNING id_sede
                    """,
                    (current_user.id_univ, request.lugar),
                )
                venue_id = cursor.fetchone()["id_sede"]

                cursor.execute(
                    """
                    CALL uniselecciones.sp_programar_partido(
                        %s, %s, NULL, %s, %s
                    )
                    """,
                    (
                        tournament_id,
                        request.id_seleccion,
                        venue_id,
                        request.fecha_hora,
                    ),
                )
                cursor.execute(
                    "SELECT currval('uniselecciones.seq_partido') AS id_partido"
                )
                match_id = cursor.fetchone()["id_partido"]
                if request.estado == "finalizado":
                    cursor.execute(
                        "CALL uniselecciones.sp_cerrar_partido(%s, %s, %s)",
                        (
                            match_id,
                            request.marcador_local,
                            request.marcador_visita,
                        ),
                    )
                cursor.execute(
                    """
                    UPDATE uniselecciones.partido
                       SET id_seleccion_calendario = %s,
                           nombre_local = %s,
                           nombre_visitante = %s,
                           nombre_rival = NULL
                     WHERE id_partido = %s
                    RETURNING id_partido, id_sel_local, id_sel_visita,
                              id_seleccion_calendario, nombre_local,
                              nombre_visitante, id_sede, fecha_hora,
                              marcador_local, marcador_visita,
                              estado::text AS estado
                    """,
                    (
                        request.id_seleccion,
                        request.equipo_local,
                        request.equipo_visitante,
                        match_id,
                    ),
                )
                match = cursor.fetchone()
    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta selección ya tiene un partido programado para ese día.",
        ) from None
    except psycopg.errors.ExclusionViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La sede está ocupada en ese horario. Elige otra hora o lugar.",
        ) from None
    except psycopg.Error:
        logger.exception("No se pudo programar el partido de la institución.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo programar el partido.",
        ) from None

    return {
        **match,
        "torneo": tournament_name,
        "temporada": season,
        "sede": request.lugar,
    }


@router.put(
    "/partidos/{match_id}/resultado",
    summary="Finalizar un partido programado de la institución",
    responses={
        403: {"description": "Solo la institución puede registrar el resultado."},
        404: {"description": "El partido no pertenece a la institución."},
        409: {"description": "El partido ya no está pendiente."},
        503: {"description": "No se pudo guardar el resultado."},
    },
)
def finalize_match(
    match_id: int,
    request: MatchScoreRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, object]:
    """Guarda el marcador final de un partido programado por la institución."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT p.estado::text AS estado
                      FROM uniselecciones.partido AS p
                      JOIN uniselecciones.seleccion AS s
                        ON s.id_seleccion = p.id_seleccion_calendario
                     WHERE p.id_partido = %s
                       AND s.id_univ = %s
                    """,
                    (match_id, current_user.id_univ),
                )
                match = cursor.fetchone()
                if match is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="No se encontró el partido de tu institución.",
                    )
                if match["estado"] != "programado":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Este partido ya fue finalizado o cancelado.",
                    )
                cursor.execute(
                    "CALL uniselecciones.sp_cerrar_partido(%s, %s, %s)",
                    (match_id, request.marcador_local, request.marcador_visita),
                )
                cursor.execute(
                    """
                    SELECT id_partido, marcador_local, marcador_visita,
                           estado::text AS estado
                      FROM uniselecciones.partido
                     WHERE id_partido = %s
                    """,
                    (match_id,),
                )
                result = cursor.fetchone()
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudo finalizar el partido de la institución.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar el resultado del partido.",
        ) from None
    return result


@router.post(
    "/entrenadores",
    status_code=status.HTTP_201_CREATED,
    summary="Crear entrenador y selección",
    responses={
        403: {"description": "Solo la institución puede crear entrenadores."},
        409: {"description": "El correo o la rama ya están registrados."},
        503: {"description": "No se pudo guardar en PostgreSQL."},
    },
)
def create_coach_and_selection(
    request: CoachSelectionRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, object]:
    """Crea entrenador/selección y envía su acceso temporal por correo."""
    temporary_password = _temporary_password()
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.usuario (
                        id_univ, nombre_completo, correo, hash_clave, rol,
                        activo, requiere_cambio_clave
                    ) VALUES (%s, %s, %s, %s, 'entrenador', true, true)
                    RETURNING id_usuario, nombre_completo, correo
                    """,
                    (
                        current_user.id_univ,
                        request.nombre_completo,
                        request.correo,
                        hash_password(temporary_password),
                    ),
                )
                coach = cursor.fetchone()
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.seleccion (
                        id_univ, id_entrenador, rama, nombre, activa
                    ) VALUES (%s, %s, %s, %s, true)
                    RETURNING id_seleccion, nombre, rama::text AS rama
                    """,
                    (
                        current_user.id_univ,
                        coach["id_usuario"],
                        request.rama,
                        request.nombre_seleccion,
                    ),
                )
                selection = cursor.fetchone()
            send_temporary_access_email(
                recipient=coach["correo"],
                recipient_name=coach["nombre_completo"],
                role="entrenador",
                university=current_user.universidad,
                temporary_password=temporary_password,
            )
    except EmailDeliveryError:
        logger.exception(
            "No se pudo enviar el acceso temporal del entrenador; se revirtió el alta."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No se pudo enviar el correo de acceso; no se creó la cuenta. "
                "Revisa la configuración SMTP."
            ),
        ) from None
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El correo ya existe o la institución ya tiene una selección "
                "de esa rama."
            ),
        ) from None
    except psycopg.Error:
        logger.exception("No se pudo crear el entrenador y su selección.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar el entrenador y su selección.",
        ) from None

    return {
        "entrenador": coach,
        "seleccion": selection,
        "correo": request.correo,
        "correo_enviado": True,
        "mensaje": (
            "Enviamos la contraseña temporal al correo del entrenador. "
            "Deberá cambiarla al iniciar sesión."
        ),
    }


@router.post(
    "/jugadores",
    status_code=status.HTTP_201_CREATED,
    summary="Crear jugador",
    responses={
        403: {"description": "Solo la institución puede dar de alta jugadores."},
        409: {"description": "El correo, matrícula o dorsal ya existe."},
        422: {"description": "La selección o el correo institucional no son válidos."},
        503: {"description": "No se pudo guardar en PostgreSQL."},
    },
)
def create_player(
    request: PlayerCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, object]:
    """Crea cuenta y jugador; la matrícula y datos privados quedan cifrados."""
    if current_user.id_univ == 1001 and not _UAA_STUDENT_EMAIL.fullmatch(
        request.correo
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Para UAA, los jugadores deben usar al + seis dígitos + @edu.uaa.mx."
            ),
        )

    temporary_password = _temporary_password()
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT id_seleccion
                      FROM uniselecciones.seleccion
                     WHERE id_seleccion = %s
                       AND id_univ = %s
                       AND activa = true
                    """,
                    (request.id_seleccion, current_user.id_univ),
                )
                selection = cursor.fetchone()
                if selection is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="Selecciona un equipo activo de tu institución.",
                    )

                cursor.execute(
                    """
                    INSERT INTO uniselecciones.usuario (
                        id_univ, nombre_completo, correo, hash_clave, rol,
                        activo, requiere_cambio_clave
                    ) VALUES (%s, %s, %s, %s, 'jugador', true, true)
                    RETURNING id_usuario, nombre_completo, correo
                    """,
                    (
                        current_user.id_univ,
                        request.nombre_completo,
                        request.correo,
                        hash_password(temporary_password),
                    ),
                )
                account = cursor.fetchone()
                cursor.execute(
                    """
                    INSERT INTO uniselecciones.jugador (
                        id_seleccion, id_usuario, nombre, posicion, numero,
                        matricula_hmac, matricula_cif, fecha_nac_cif,
                        telefono_cif, contacto_emergencia_cif, tipo_sangre_cif,
                        alergias_cif
                    ) VALUES (
                        %s, %s, %s, %s::uniselecciones.posicion_basket, %s,
                        uniselecciones.fn_hmac_matricula(%s, %s),
                        uniselecciones.fn_cifrar(%s),
                        uniselecciones.fn_cifrar(%s),
                        uniselecciones.fn_cifrar(%s),
                        uniselecciones.fn_cifrar(%s),
                        uniselecciones.fn_cifrar(%s),
                        uniselecciones.fn_cifrar(%s)
                    )
                    RETURNING id_jugador, id_seleccion, numero,
                              posicion::text AS posicion
                    """,
                    (
                        request.id_seleccion,
                        account["id_usuario"],
                        request.nombre_completo,
                        request.posicion,
                        request.numero,
                        current_user.id_univ,
                        request.matricula,
                        request.matricula,
                        request.fecha_nacimiento.isoformat()
                        if request.fecha_nacimiento
                        else None,
                        request.telefono,
                        request.contacto_emergencia,
                        request.tipo_sangre,
                        request.alergias,
                    ),
                )
                player = cursor.fetchone()
            send_temporary_access_email(
                recipient=account["correo"],
                recipient_name=account["nombre_completo"],
                role="jugador",
                university=current_user.universidad,
                temporary_password=temporary_password,
            )
    except HTTPException:
        raise
    except EmailDeliveryError:
        logger.exception(
            "No se pudo enviar el acceso temporal del jugador; se revirtió el alta."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No se pudo enviar el correo de acceso; no se creó la cuenta. "
                "Revisa la configuración SMTP."
            ),
        ) from None
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo, matrícula o dorsal ya está registrado.",
        ) from None
    except psycopg.Error:
        logger.exception("No se pudo crear la cuenta y ficha del jugador.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar el jugador en la base de datos.",
        ) from None

    return {
        "jugador": player,
        "correo": request.correo,
        "correo_enviado": True,
        "mensaje": (
            "Enviamos la contraseña temporal al correo del jugador. "
            "Deberá cambiarla al iniciar sesión."
        ),
    }


@router.patch(
    "/cuentas/{user_id}",
    summary="Activar o desactivar una cuenta de la institución",
)
def set_account_status(
    user_id: int,
    request: AccountStatusRequest,
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
) -> dict[str, object]:
    if user_id == current_user.id_usuario:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La cuenta institucional que inició sesión no se puede desactivar.",
        )
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    UPDATE uniselecciones.usuario
                       SET activo = %s
                     WHERE id_usuario = %s
                       AND id_univ = %s
                       AND rol <> 'institucion'
                    RETURNING id_usuario, nombre_completo, correo,
                              rol::text AS rol, activo
                    """,
                    (request.activo, user_id, current_user.id_univ),
                )
                account = cursor.fetchone()
                if account is not None and account["rol"] == "entrenador":
                    cursor.execute(
                        """
                        UPDATE uniselecciones.seleccion
                           SET activa = %s
                         WHERE id_entrenador = %s
                        """,
                        (request.activo, user_id),
                    )
                elif account is not None and account["rol"] == "jugador":
                    cursor.execute(
                        """
                        UPDATE uniselecciones.jugador
                           SET estado = %s::uniselecciones.estado_plantilla,
                               disponible = %s
                         WHERE id_usuario = %s
                        """,
                        (
                            "activo" if request.activo else "inactivo",
                            request.activo,
                            user_id,
                        ),
                    )
    except psycopg.Error:
        logger.exception("No se pudo cambiar el estado de la cuenta.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo actualizar la cuenta.",
        ) from None
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró una cuenta administrable con ese identificador.",
        )
    return account


@router.post(
    "/cuentas/{user_id}/restablecer-clave",
    summary="Generar una contraseña temporal nueva",
)
def reset_account_password(
    user_id: int,
    current_user: Annotated[AuthenticatedUser, Depends(_institution_user)],
    # El tipo de retorno es dict[str, object] y no dict[str, str] porque la
    # respuesta incluye el booleano "correo_enviado". Con la anotación de
    # cadenas, FastAPI validaba la respuesta, rechazaba el booleano y la
    # llamada terminaba en 500 aunque la contraseña sí se hubiera cambiado.
) -> dict[str, object]:
    if user_id == current_user.id_usuario:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Usa el cambio de contraseña de tu propia cuenta.",
        )
    temporary_password = _temporary_password()
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    UPDATE uniselecciones.usuario
                       SET hash_clave = %s,
                           requiere_cambio_clave = true
                     WHERE id_usuario = %s
                       AND id_univ = %s
                       AND rol <> 'institucion'
                       AND activo = true
                    RETURNING nombre_completo, correo, rol::text AS rol
                    """,
                    (
                        hash_password(temporary_password),
                        user_id,
                        current_user.id_univ,
                    ),
                )
                account = cursor.fetchone()
            updated = account is not None
            if account is not None:
                send_temporary_access_email(
                    recipient=account["correo"],
                    recipient_name=account["nombre_completo"],
                    role=account["rol"],
                    university=current_user.universidad,
                    temporary_password=temporary_password,
                )
    except EmailDeliveryError:
        logger.exception(
            "No se pudo enviar la clave temporal nueva; "
            "se revirtió el restablecimiento."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No se pudo enviar el correo de acceso; la contraseña no cambió. "
                "Revisa la configuración SMTP."
            ),
        ) from None
    except psycopg.Error:
        logger.exception("No se pudo restablecer la contraseña.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo restablecer la contraseña.",
        ) from None
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró una cuenta activa administrable.",
        )
    return {
        "correo": account["correo"],
        "correo_enviado": True,
        "mensaje": (
            "Enviamos una nueva contraseña temporal. Deberá cambiarla al entrar."
        ),
    }
