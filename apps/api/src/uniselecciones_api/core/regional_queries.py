"""Consultas distribuidas de fragmentos regionales PostgreSQL."""

import logging
import os

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from uniselecciones_api.core.config import settings

logger = logging.getLogger(__name__)

REGIONAL_NODES = {
    "AGS": ("PG_AGS_HOST", "PG_AGS_PORT", "5432"),
    "JAL": ("PG_JALISCO_HOST", "PG_JALISCO_PORT", "5433"),
    "ZAC": ("PG_ZACATECAS_HOST", "PG_ZACATECAS_PORT", "5434"),
}

EXPECTED_NODE_NAMES = {
    "AGS": "pg_ags",
    "JAL": "pg_jalisco",
    "ZAC": "pg_zacatecas",
}

PLAYER_QUERY = """
    SELECT j.id_univ,
           j.id_seleccion,
           j.seudonimo,
           j.posicion::text AS posicion,
           j.numero,
           j.disponible,
           d.region::text AS region,
           d.nodo
      FROM uniselecciones.v_jugador_seudonimo AS j
      JOIN uniselecciones.v_directorio_fragmentos AS d
        ON d.id_univ = j.id_univ
     ORDER BY j.id_univ, j.id_seleccion, j.seudonimo
"""

SECURITY_CONFIGURATION_QUERY = """
    SELECT
        set_config('app.region_nodo', %s, true),
        set_config('app.cripto_key', %s, true),
        set_config('app.matricula_key', %s, true),
        set_config('app.enforce_cp', %s, true)
"""


class RegionalQueryUnavailable(Exception):
    """Indica qué nodos no respondieron a una consulta distribuida."""

    def __init__(self, regions: list[str]):
        self.regions = regions
        super().__init__(
            "No respondieron los nodos regionales: " + ", ".join(regions)
        )


class RegionalDataIntegrityError(Exception):
    """Indica datos duplicados o asignados a un fragmento incorrecto."""


def _regional_connection_info(region: str) -> str:
    """Construye la conexión de una región conservando las opciones TLS."""
    host_variable, port_variable, default_port = REGIONAL_NODES[region]

    host = os.getenv(host_variable) or os.getenv("API_DB_HOST", "127.0.0.1")
    port = os.getenv(port_variable, default_port)

    return make_conninfo(
        settings.database_url,
        host=host,
        port=port,
        connect_timeout=3,
    )


def _query_region(region: str) -> list[dict[str, object]]:
    """Consulta el fragmento de jugadores de una región."""
    connection_info = _regional_connection_info(region)

    with psycopg.connect(connection_info) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                SECURITY_CONFIGURATION_QUERY,
                (
                    region,
                    settings.cripto_key,
                    settings.matricula_key,
                    str(settings.enforce_cp).lower(),
                ),
            )

        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(PLAYER_QUERY)
            return cursor.fetchall()


def fetch_all_regional_players() -> dict[str, object]:
    """
    Consulta los tres fragmentos y combina sus resultados.

    Valida que la región y el nodo del directorio coincidan con el
    fragmento consultado. Si hay fallos o inconsistencias, no devuelve
    un resultado que pueda confundirse con una consulta global completa.
    """
    combined: list[dict[str, object]] = []
    failed_regions: list[str] = []
    seen: set[tuple[object, object, object]] = set()

    for region in REGIONAL_NODES:
        try:
            rows = _query_region(region)
        except psycopg.Error:
            logger.exception("No respondió el nodo regional %s.", region)
            failed_regions.append(region)
            continue

        for row in rows:
            actual_region = str(row["region"]).upper()
            actual_node = row["nodo"]
            expected_node = EXPECTED_NODE_NAMES[region]

            if actual_region != region or actual_node != expected_node:
                raise RegionalDataIntegrityError(
                    "El nodo "
                    f"{region} devolvió un registro asignado a "
                    f"{actual_region}/{actual_node}."
                )

            key = (
                row["id_univ"],
                row["id_seleccion"],
                row["seudonimo"],
            )

            if key in seen:
                raise RegionalDataIntegrityError(
                    f"Registro duplicado detectado al consultar {region}."
                )

            seen.add(key)

            combined.append(
                {
                    "id_univ": row["id_univ"],
                    "id_seleccion": row["id_seleccion"],
                    "seudonimo": row["seudonimo"],
                    "posicion": row["posicion"],
                    "numero": row["numero"],
                    "disponible": row["disponible"],
                    "region": actual_region,
                }
            )

    if failed_regions:
        raise RegionalQueryUnavailable(failed_regions)

    return {
        "completa": True,
        "nodos_consultados": list(REGIONAL_NODES),
        "total": len(combined),
        "jugadores": combined,
    }
