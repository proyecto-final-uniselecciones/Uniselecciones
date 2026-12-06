"""Punto de entrada de la aplicación FastAPI."""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from uniselecciones_api import __version__
from uniselecciones_api.api.routes.auth import router as auth_router
from uniselecciones_api.api.routes.coach import router as coach_router
from uniselecciones_api.api.routes.health import router as health_router
from uniselecciones_api.api.routes.institution import router as institution_router
from uniselecciones_api.api.routes.mongo_diagnostics import (
    router as mongo_diagnostics_router,
)
from uniselecciones_api.api.routes.player import router as player_router
from uniselecciones_api.api.routes.regional import router as regional_router
from uniselecciones_api.api.routes.universities import router as universities_router
from uniselecciones_api.api.routes.workspace import router as workspace_router
from uniselecciones_api.core.middleware import add_error_handling_middleware

app = FastAPI(
    title="UniSelecciones API",
    description=(
        "API REST de UniSelecciones para autenticación y acceso a PostgreSQL."
    ),
    version=__version__,
)

add_error_handling_middleware(app)
cors_allowed_origins = [
    "https://proyecto-final-uniselecciones.github.io",
    *[
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ],
]
cors_allowed_origins = list(dict.fromkeys(cors_allowed_origins))
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins,
    allow_origin_regex=(
        r"^http://(localhost|127\.0\.0\.1|"
        r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"192\.168\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})"
        r"(:\d+)?$"
    ),
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(universities_router)
app.include_router(institution_router)
app.include_router(mongo_diagnostics_router)
app.include_router(workspace_router)
app.include_router(coach_router)
app.include_router(player_router)
app.include_router(regional_router)
