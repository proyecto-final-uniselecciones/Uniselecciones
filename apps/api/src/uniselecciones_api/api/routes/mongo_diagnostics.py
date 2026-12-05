"""Diagnóstico autenticado de lectura/escritura en MongoDB."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.core.mongo import (
    MongoConfigurationError,
    MongoRoundTripError,
    verify_write_read_delete,
)
from uniselecciones_api.schemas.auth import AuthenticatedUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/institucion", tags=["institucion"])


class MongoDiagnosticResponse(BaseModel):
    """Resultado de la comprobación de permisos de lectura y escritura."""

    status: Literal["ok"]
    operations: list[Literal["write", "read", "delete"]]


@router.post(
    "/integraciones/mongodb/verificar",
    response_model=MongoDiagnosticResponse,
    summary="Verificar lectura y escritura en MongoDB",
    responses={
        403: {"description": "Solo una institución puede ejecutar el diagnóstico."},
        503: {
            "description": "MongoDB no está disponible o no tiene configuración válida."
        },
    },
)
def verify_mongodb_integration(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> MongoDiagnosticResponse:
    """Escribe, lee y elimina un documento sintético; no almacena datos personales."""
    if current_user.rol != "institucion":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación está reservada a la institución.",
        )

    try:
        verify_write_read_delete()
    except (MongoConfigurationError, MongoRoundTripError, PyMongoError):
        logger.warning(
            "Falló el diagnóstico MongoDB para la institución %s.",
            current_user.id_univ,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB no está disponible para lectura y escritura.",
        ) from None

    return MongoDiagnosticResponse(
        status="ok",
        operations=["write", "read", "delete"],
    )
