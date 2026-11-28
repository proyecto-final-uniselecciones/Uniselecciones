"""Envío SMTP de credenciales temporales de UniSelecciones."""

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from uniselecciones_api.core.config import settings


class EmailDeliveryError(RuntimeError):
    """El correo de acceso no pudo entregarse al servidor SMTP."""


def send_temporary_access_email(
    *,
    recipient: str,
    recipient_name: str,
    role: str,
    university: str,
    temporary_password: str,
) -> None:
    """Envía credenciales sin guardarlas ni registrarlas en logs."""
    message = EmailMessage()
    message["Subject"] = "Tu acceso a UniSelecciones"
    message["From"] = formataddr(
        (settings.mail_from_name, settings.mail_from_address), charset="utf-8"
    )
    message["To"] = recipient
    message.set_content(
        f"""Hola {recipient_name},

La institución {university} creó tu cuenta de {role} en UniSelecciones.

Correo para iniciar sesión: {recipient}
Contraseña temporal: {temporary_password}

Al iniciar sesión, la app te pedirá crear una contraseña propia antes de
permitirte continuar.

Si no esperabas este correo, comunícate con la institución.
"""
    )

    if settings.mail_smtp_ssl and settings.mail_smtp_starttls:
        raise EmailDeliveryError(
            "La configuración SMTP no puede usar SSL y STARTTLS a la vez."
        )
    if bool(settings.mail_smtp_username) != bool(settings.mail_smtp_password):
        raise EmailDeliveryError("Configura juntos el usuario y la contraseña SMTP.")

    try:
        if settings.mail_smtp_ssl:
            with smtplib.SMTP_SSL(
                settings.mail_smtp_host,
                settings.mail_smtp_port,
                timeout=settings.mail_smtp_timeout_seconds,
                context=ssl.create_default_context(),
            ) as client:
                _deliver(client, message)
            return

        with smtplib.SMTP(
            settings.mail_smtp_host,
            settings.mail_smtp_port,
            timeout=settings.mail_smtp_timeout_seconds,
        ) as client:
            if settings.mail_smtp_starttls:
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
            _deliver(client, message)
    except (OSError, smtplib.SMTPException) as error:
        raise EmailDeliveryError("No se pudo entregar el correo temporal.") from error


def _deliver(client: smtplib.SMTP, message: EmailMessage) -> None:
    if settings.mail_smtp_username:
        client.login(settings.mail_smtp_username, settings.mail_smtp_password)
    client.send_message(message)
