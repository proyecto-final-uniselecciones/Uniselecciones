"""Operaciones acotadas con el almacén de documentos MongoDB."""

import logging
from datetime import UTC, datetime
from uuid import uuid4

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from uniselecciones_api.core.config import settings

logger = logging.getLogger(__name__)


class MongoConfigurationError(RuntimeError):
    """La configuración de acceso a MongoDB está incompleta."""


class MongoRoundTripError(RuntimeError):
    """MongoDB no devolvió el documento que se escribió."""


def verify_write_read_delete() -> None:
    """Comprueba escritura, lectura y limpieza sin conservar datos del usuario."""
    if not settings.mongo_username or not settings.mongo_password:
        raise MongoConfigurationError("Faltan las credenciales de MongoDB.")

    client = MongoClient(
        host=settings.mongo_host,
        port=settings.mongo_port,
        username=settings.mongo_username,
        password=settings.mongo_password,
        authSource=settings.mongo_auth_source,
        serverSelectionTimeoutMS=settings.mongo_timeout_ms,
        connectTimeoutMS=settings.mongo_timeout_ms,
    )
    collection = None
    probe_id = uuid4().hex
    cleanup_needed = False

    try:
        collection = client[settings.mongo_database]["integration_probes"]
        cleanup_needed = True
        collection.insert_one(
            {
                "_id": probe_id,
                "purpose": "issue-41-integration-check",
                "created_at": datetime.now(UTC),
            }
        )
        stored = collection.find_one(
            {"_id": probe_id},
            {"_id": 1, "purpose": 1},
        )
        if stored is None or stored.get("purpose") != "issue-41-integration-check":
            raise MongoRoundTripError("No se leyó el documento recién escrito.")
        deleted = collection.delete_one({"_id": probe_id})
        if deleted.deleted_count != 1:
            raise MongoRoundTripError("No se limpió el documento de comprobación.")
        cleanup_needed = False
    except (MongoRoundTripError, PyMongoError):
        if cleanup_needed and collection is not None:
            try:
                collection.delete_one({"_id": probe_id})
            except PyMongoError:
                # No ocultar el fallo principal; cualquier residuo no contiene
                # datos personales y puede identificarse por su propósito.
                logger.warning(
                    "No se pudo eliminar el documento sintético de diagnóstico MongoDB."
                )
        raise
    finally:
        client.close()
