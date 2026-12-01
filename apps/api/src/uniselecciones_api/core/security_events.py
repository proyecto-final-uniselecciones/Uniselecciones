"""Registro de eventos de seguridad para la autenticación."""

import ipaddress
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock

from uniselecciones_api.core.config import PROJECT_ROOT

LOGGER_NAME = "uniselecciones.security.auth"
MAX_LOG_BYTES = 1_048_576
BACKUP_COUNT = 5

_HANDLER_LOCK = Lock()
_HANDLERS: dict[str, RotatingFileHandler] = {}

ALLOWED_REASONS = {
    "invalid_credentials",
    "inactive_account",
}


def _get_log_path() -> Path:
    """Obtiene la ruta configurable del registro de seguridad."""

    configured_path = os.getenv(
        "AUTH_SECURITY_LOG",
        "var/log/uniselecciones-auth.log",
    ).strip()

    path = Path(configured_path).expanduser()

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    return path.resolve()


def _get_security_logger(
    log_path: Path,
) -> tuple[logging.Logger, RotatingFileHandler]:
    """Obtiene un logger con rotación de archivos."""

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    handler_key = str(log_path)

    with _HANDLER_LOCK:
        handler = _HANDLERS.get(handler_key)

        if handler is None:
            log_path.parent.mkdir(
                parents=True,
                exist_ok=True,
                mode=0o750,
            )

            handler = RotatingFileHandler(
                log_path,
                maxBytes=MAX_LOG_BYTES,
                backupCount=BACKUP_COUNT,
                encoding="utf-8",
            )

            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )

            logger.addHandler(handler)
            _HANDLERS[handler_key] = handler

    return logger, handler


def record_login_failure(
    client_ip: str | None,
    reason: str,
) -> None:
    """Registra un intento de autenticación fallido sin datos sensibles."""

    if reason not in ALLOWED_REASONS:
        raise ValueError("Motivo de evento de autenticación no permitido.")

    try:
        normalized_ip = (
            ipaddress.ip_address(client_ip).compressed if client_ip else "unknown"
        )
    except ValueError:
        normalized_ip = "unknown"

    try:
        log_path = _get_log_path()
        logger, handler = _get_security_logger(log_path)

        logger.info(
            "AUTH_FAILURE event=login_failed client_ip=%s reason=%s",
            normalized_ip,
            reason,
        )

        handler.flush()
        log_path.chmod(0o640)

    except OSError:
        logging.getLogger(__name__).exception(
            "No se pudo escribir un evento de seguridad."
        )
