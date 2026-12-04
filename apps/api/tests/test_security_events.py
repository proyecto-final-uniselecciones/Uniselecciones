"""Pruebas del registro de eventos de seguridad."""

import logging
import os
import stat

import pytest

from uniselecciones_api.core import security_events


@pytest.fixture
def security_log(tmp_path, monkeypatch):
    """Prepara un registro aislado para cada prueba."""

    logger = logging.getLogger(security_events.LOGGER_NAME)

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    security_events._HANDLERS.clear()

    log_path = tmp_path / "var" / "log" / "auth.log"
    monkeypatch.setattr(
        security_events,
        "_get_log_path",
        lambda: log_path,
    )

    yield log_path

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    security_events._HANDLERS.clear()


def test_records_failed_login_with_ipv4(security_log):
    """Registra la IP y el motivo del intento fallido."""

    security_events.record_login_failure(
        "192.168.1.20",
        "invalid_credentials",
    )

    content = security_log.read_text(encoding="utf-8")

    assert "AUTH_FAILURE" in content
    assert "event=login_failed" in content
    assert "client_ip=192.168.1.20" in content
    assert "reason=invalid_credentials" in content


def test_normalizes_ipv6_address(security_log):
    """Normaliza direcciones IPv6 antes de registrarlas."""

    security_events.record_login_failure(
        "2001:0db8:0000:0000:0000:0000:0000:0001",
        "inactive_account",
    )

    content = security_log.read_text(encoding="utf-8")

    assert "client_ip=2001:db8::1" in content
    assert "reason=inactive_account" in content


def test_invalid_ip_is_recorded_as_unknown(security_log):
    """No confía en direcciones IP malformadas."""

    security_events.record_login_failure(
        "ip-no-valida",
        "invalid_credentials",
    )

    content = security_log.read_text(encoding="utf-8")

    assert "client_ip=unknown" in content


def test_log_does_not_contain_credentials(security_log):
    """El evento no debe incluir contraseñas, correos ni tokens."""

    security_events.record_login_failure(
        "127.0.0.1",
        "invalid_credentials",
    )

    content = security_log.read_text(encoding="utf-8")

    assert "password" not in content.lower()
    assert "correo@" not in content
    assert "token" not in content.lower()


def test_rejects_unapproved_event_reason(security_log):
    """Rechaza motivos arbitrarios que podrían manipular el registro."""

    with pytest.raises(ValueError):
        security_events.record_login_failure(
            "127.0.0.1",
            "invalid_credentials\nIP=1.2.3.4",
        )

    assert not security_log.exists()


def test_log_file_has_restricted_permissions(security_log):
    """El archivo de eventos debe tener permisos 640."""

    if os.name == "nt":
        pytest.skip("Windows no expone permisos POSIX 640 para archivos.")

    security_events.record_login_failure(
        "127.0.0.1",
        "invalid_credentials",
    )

    permissions = stat.S_IMODE(security_log.stat().st_mode)

    assert permissions == 0o640
