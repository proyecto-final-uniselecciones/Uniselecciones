"""Operaciones reservadas para la institución propietaria de los equipos."""

import logging
import re
import secrets
from datetime import date
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, field_validator

from uniselecciones_api.core.database import connect_db
from uniselecciones_api.core.dependencies import get_current_user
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
    except psycopg.Error:
        logger.exception("No se pudo consultar la administración institucional.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo cargar la información de la institución.",
        ) from None

    return {"selecciones": selections, "cuentas": accounts}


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
) -> dict[str, str]:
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
