"""Endpoints de autenticación."""

import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, status
from psycopg.rows import dict_row

from uniselecciones_api.core.config import settings
from uniselecciones_api.core.database import connect_db
from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.core.security import (
    create_access_token,
    hash_password,
    perform_dummy_password_check,
    verify_password,
)
from uniselecciones_api.core.security_events import record_login_failure
from uniselecciones_api.schemas.auth import (
    AuthenticatedUser,
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegisterResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Iniciar sesión",
    responses={
        401: {"description": "Correo o contraseña incorrectos."},
        403: {"description": "La cuenta está desactivada."},
        503: {"description": "La base de datos no está disponible."},
    },
)
def login(credentials: LoginRequest, request: Request) -> LoginResponse:
    """Verifica credenciales contra PostgreSQL y devuelve un JWT."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT a.id_usuario, a.id_univ, a.nombre_completo, a.correo,
                           a.rol::text AS rol, a.hash_clave, a.activo,
                           a.requiere_cambio_clave,
                           u.nombre AS universidad
                      FROM uniselecciones.usuario AS a
                      JOIN uniselecciones.universidad AS u
                        ON u.id_univ = a.id_univ
                     WHERE lower(a.correo) = %s
                     LIMIT 1
                    """,
                    (credentials.email,),
                )
                account = cursor.fetchone()
    except psycopg.Error:
        logger.exception("No se pudo consultar PostgreSQL durante el login.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La base de datos no está disponible.",
        ) from None

    if account is None:
        record_login_failure(
            request.client.host if request.client else None,
            "invalid_credentials",
        )
        perform_dummy_password_check(credentials.password)
        raise _invalid_credentials()

    if not verify_password(credentials.password, account["hash_clave"]):
        record_login_failure(
            request.client.host if request.client else None,
            "invalid_credentials",
        )
        raise _invalid_credentials()

    if not account["activo"]:
        record_login_failure(
            request.client.host if request.client else None,
            "inactive_account",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta está desactivada.",
        )

    user = AuthenticatedUser(
        id_usuario=account["id_usuario"],
        id_univ=account["id_univ"],
        nombre_completo=account["nombre_completo"],
        correo=account["correo"],
        rol=account["rol"],
        universidad=account["universidad"],
        requiere_cambio_clave=account.get("requiere_cambio_clave", False),
    )

    token = create_access_token(
        user_id=user.id_usuario,
        email=user.correo,
        role=user.rol,
    )

    return LoginResponse(
        access_token=token,
        expires_in=settings.access_token_minutes * 60,
        user=user,
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una cuenta",
    responses={
        409: {"description": "El correo ya está registrado."},
        422: {"description": "La universidad o el correo no es válido."},
        503: {"description": "La base de datos no está disponible."},
    },
)
def register(credentials: RegisterRequest) -> RegisterResponse:
    """Crea una cuenta institucional activa y devuelve un JWT."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT id_univ, nombre, region::text AS region
                      FROM uniselecciones.universidad
                     WHERE id_univ = %s
                    """,
                    (credentials.id_univ,),
                )
                university = cursor.fetchone()

                if university is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="Selecciona una universidad del catálogo.",
                    )

                if university["region"] != settings.region_nodo:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=(
                            f"La universidad pertenece al nodo {university['region']}; "
                            f"esta API está conectada al nodo {settings.region_nodo}."
                        ),
                    )

                cursor.execute(
                    """
                    INSERT INTO uniselecciones.usuario (
                        id_univ, nombre_completo, correo, hash_clave, rol, activo
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id_usuario, id_univ, nombre_completo, correo,
                              rol::text AS rol
                    """,
                    (
                        university["id_univ"],
                        credentials.nombre_completo,
                        credentials.email,
                        hash_password(credentials.password),
                        credentials.rol,
                        True,
                    ),
                )

                account = cursor.fetchone()
                account["universidad"] = university["nombre"]

    except HTTPException:
        raise
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta con ese correo.",
        ) from None
    except psycopg.Error:
        logger.exception("No se pudo crear una cuenta en PostgreSQL.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo registrar la cuenta en la base de datos.",
        ) from None

    user = AuthenticatedUser(
        id_usuario=account["id_usuario"],
        id_univ=account["id_univ"],
        nombre_completo=account["nombre_completo"],
        correo=account["correo"],
        rol=account["rol"],
        universidad=account["universidad"],
        requiere_cambio_clave=account.get("requiere_cambio_clave", False),
    )

    token = create_access_token(
        user_id=user.id_usuario,
        email=user.correo,
        role=user.rol,
    )

    return RegisterResponse(
        message="Cuenta creada. Ya puedes entrar a UniSelecciones.",
        access_token=token,
        expires_in=settings.access_token_minutes * 60,
        user=user,
    )


@router.get(
    "/me",
    response_model=AuthenticatedUser,
    summary="Consultar perfil del usuario autenticado",
    responses={
        401: {"description": "Token de acceso inválido o ausente."},
        403: {"description": "La cuenta está desactivada."},
        503: {"description": "No se pudo verificar la cuenta."},
    },
)
def read_current_user_profile(
    current_user: Annotated[
        AuthenticatedUser,
        Depends(get_current_user),
    ],
) -> AuthenticatedUser:
    """Devuelve el perfil del usuario autenticado."""
    return current_user


@router.post(
    "/change-password",
    summary="Cambiar la contraseña",
    responses={
        400: {"description": "La contraseña actual no coincide."},
        401: {"description": "Token de acceso inválido o ausente."},
        503: {"description": "No se pudo actualizar la contraseña."},
    },
)
def change_password(
    request: ChangePasswordRequest,
    current_user: Annotated[
        AuthenticatedUser,
        Depends(get_current_user),
    ],
) -> dict[str, str]:
    """Actualiza la clave y elimina el requisito de primer acceso."""
    try:
        with connect_db() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT hash_clave
                      FROM uniselecciones.usuario
                     WHERE id_usuario = %s AND activo = true
                    """,
                    (current_user.id_usuario,),
                )
                account = cursor.fetchone()
                if account is None or not verify_password(
                    request.clave_actual, account["hash_clave"]
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="La contraseña actual no coincide.",
                    )
                cursor.execute(
                    """
                    UPDATE uniselecciones.usuario
                       SET hash_clave = %s,
                           requiere_cambio_clave = false
                     WHERE id_usuario = %s
                    """,
                    (hash_password(request.clave_nueva), current_user.id_usuario),
                )
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("No se pudo cambiar la contraseña del usuario.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo actualizar la contraseña.",
        ) from None

    return {"message": "Contraseña actualizada."}


def _invalid_credentials() -> HTTPException:
    """Genera una respuesta estándar para credenciales incorrectas."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Correo o contraseña incorrectos.",
        headers={"WWW-Authenticate": "Bearer"},
    )
