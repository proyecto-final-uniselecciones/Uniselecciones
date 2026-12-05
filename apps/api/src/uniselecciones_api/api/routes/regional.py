"""Consultas agregadas entre fragmentos regionales."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from uniselecciones_api.core.dependencies import get_current_user
from uniselecciones_api.core.regional_queries import (
    RegionalDataIntegrityError,
    RegionalQueryUnavailable,
    fetch_all_regional_players,
)
from uniselecciones_api.schemas.auth import AuthenticatedUser

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/regional", tags=["consultas regionales"])


@router.get(
    "/jugadores/resumen",
    summary="Consultar el resumen de jugadores de las tres regiones",
    responses={
        503: {"description": "Uno o más nodos regionales no están disponibles."},
    },
)
def regional_players_summary(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> dict[str, object]:
    """Devuelve únicamente cantidades agregadas, sin datos de jugadores."""
    try:
        result = fetch_all_regional_players()
    except RegionalQueryUnavailable as error:
        logger.warning("Consulta regional incompleta: %s", error.regions)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "mensaje": "No se pudo completar la consulta regional.",
                "regiones_no_disponibles": error.regions,
            },
        ) from None
    except RegionalDataIntegrityError:
        logger.exception("Se detectaron duplicados entre fragmentos regionales.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Se detectó una inconsistencia entre fragmentos regionales.",
        ) from None

    players = result["jugadores"]
    counts = {
        region: sum(1 for player in players if player["region"] == region)
        for region in result["nodos_consultados"]
    }

    return {
        "completa": True,
        "nodos_consultados": result["nodos_consultados"],
        "total_jugadores": result["total"],
        "jugadores_por_region": counts,
    }
