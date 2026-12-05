"""Configuración local de la API; los secretos se leen desde el .env ignorado."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

PROJECT_ROOT = Path(__file__).resolve().parents[5]
load_dotenv(PROJECT_ROOT / ".env")


def _database_url() -> str:
    """Construye la conexión PostgreSQL con la configuración TLS indicada."""
    region = os.getenv("APP_REGION_NODO", "AGS").strip().upper()
    port_names = {
        "AGS": ("PG_AGS_PORT", "5432"),
        "JAL": ("PG_JALISCO_PORT", "5433"),
        "ZAC": ("PG_ZACATECAS_PORT", "5434"),
    }
    if region not in port_names:
        raise RuntimeError("APP_REGION_NODO debe ser AGS, JAL o ZAC.")

    sslmode = os.getenv("API_DB_SSLMODE", "prefer").strip().lower()

    allowed_modes = {
        "disable",
        "allow",
        "prefer",
        "require",
        "verify-ca",
        "verify-full",
    }

    if sslmode not in allowed_modes:
        raise RuntimeError("API_DB_SSLMODE debe contener un modo SSL válido.")

    connection_options = {"sslmode": sslmode}

    sslrootcert = os.getenv("API_DB_SSLROOTCERT", "").strip()

    if sslrootcert:
        cert_path = Path(sslrootcert)

        if not cert_path.is_absolute():
            cert_path = PROJECT_ROOT / cert_path

        cert_path = cert_path.resolve()

        if not cert_path.is_file():
            raise RuntimeError(f"No se encontró el certificado CA: {cert_path}")

        connection_options["sslrootcert"] = str(cert_path)

    elif sslmode in {"verify-ca", "verify-full"}:
        raise RuntimeError(
            "Configura API_DB_SSLROOTCERT para verificar el certificado TLS."
        )

    explicit_url = os.getenv("DATABASE_URL")

    if explicit_url:
        return make_conninfo(
            explicit_url,
            **connection_options,
        )

    password = os.getenv("API_DB_PASSWORD") or os.getenv("POSTGRES_PASSWORD", "")
    port_variable, default_port = port_names[region]

    if not password or password.startswith("replace_with_"):
        raise RuntimeError(
            "Configura API_DB_PASSWORD o POSTGRES_PASSWORD en el .env del proyecto."
        )

    return make_conninfo(
        host=os.getenv("API_DB_HOST", "127.0.0.1"),
        port=os.getenv(port_variable, default_port),
        user=os.getenv("API_DB_USER") or os.getenv("POSTGRES_USER", "uniselecciones"),
        password=password,
        dbname=os.getenv("POSTGRES_DB", "uniselecciones"),
        connect_timeout=3,
        **connection_options,
    )


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32 or secret.startswith("replace_with_"):
        raise RuntimeError(
            "Configura JWT_SECRET con al menos 32 caracteres en el .env del proyecto."
        )
    return secret


def _required_key(name: str) -> str:
    """Valida una llave criptográfica de al menos 256 bits."""
    key = os.getenv(name, "")
    if (
        len(key) < 64
        or key.startswith("replace_with_")
        or any(character.isspace() for character in key)
    ):
        raise RuntimeError(
            f"Configura {name} con una llave aleatoria de al menos 64 caracteres."
        )
    return key


def _region_nodo() -> str:
    region = os.getenv("APP_REGION_NODO", "").upper()
    if region not in {"AGS", "JAL", "ZAC"}:
        raise RuntimeError("APP_REGION_NODO debe ser AGS, JAL o ZAC.")
    return region


def _enforce_cp() -> bool:
    value = os.getenv("APP_ENFORCE_CP", "false").lower()
    if value not in {"true", "false"}:
        raise RuntimeError("APP_ENFORCE_CP debe ser true o false.")
    return value == "true"


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name, str(default)).strip().lower()
    if value not in {"true", "false"}:
        raise RuntimeError(f"{name} debe ser true o false.")
    return value == "true"


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_secret: str
    access_token_minutes: int
    region_nodo: str
    cripto_key: str
    matricula_key: str
    enforce_cp: bool
    mongo_host: str = "127.0.0.1"
    mongo_port: int = 27017
    mongo_database: str = "uniselecciones_analytics"
    mongo_username: str = ""
    mongo_password: str = ""
    mongo_auth_source: str = "admin"
    mongo_timeout_ms: int = 1500
    mail_smtp_host: str = "127.0.0.1"
    mail_smtp_port: int = 1025
    mail_smtp_username: str = ""
    mail_smtp_password: str = ""
    mail_smtp_starttls: bool = False
    mail_smtp_ssl: bool = False
    mail_smtp_timeout_seconds: int = 10
    mail_from_address: str = "no-reply@uniselecciones.local"
    mail_from_name: str = "UniSelecciones"
    jwt_issuer: str = "uniselecciones-api"


settings = Settings(
    database_url=_database_url(),
    jwt_secret=_jwt_secret(),
    access_token_minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "60")),
    region_nodo=_region_nodo(),
    cripto_key=_required_key("APP_CRIPTO_KEY"),
    matricula_key=_required_key("APP_MATRICULA_KEY"),
    enforce_cp=_enforce_cp(),
    mongo_host=os.getenv("MONGO_HOST", "127.0.0.1").strip(),
    mongo_port=int(os.getenv("MONGO_PORT", "27017")),
    mongo_database=os.getenv("MONGO_DATABASE", "uniselecciones_analytics").strip(),
    mongo_username=os.getenv("MONGO_API_USERNAME")
    or os.getenv("MONGO_INITDB_ROOT_USERNAME", ""),
    mongo_password=os.getenv("MONGO_API_PASSWORD")
    or os.getenv("MONGO_INITDB_ROOT_PASSWORD", ""),
    mongo_auth_source=os.getenv("MONGO_AUTH_SOURCE", "admin").strip(),
    mongo_timeout_ms=int(os.getenv("MONGO_TIMEOUT_MS", "1500")),
    mail_smtp_host=os.getenv("MAIL_SMTP_HOST", "127.0.0.1").strip(),
    mail_smtp_port=int(os.getenv("MAIL_SMTP_PORT", "1025")),
    mail_smtp_username=os.getenv("MAIL_SMTP_USERNAME", "").strip(),
    mail_smtp_password=os.getenv("MAIL_SMTP_PASSWORD", ""),
    mail_smtp_starttls=_env_bool("MAIL_SMTP_STARTTLS"),
    mail_smtp_ssl=_env_bool("MAIL_SMTP_SSL"),
    mail_smtp_timeout_seconds=int(os.getenv("MAIL_SMTP_TIMEOUT_SECONDS", "10")),
    mail_from_address=os.getenv(
        "MAIL_FROM_ADDRESS", "no-reply@uniselecciones.local"
    ).strip(),
    mail_from_name=os.getenv("MAIL_FROM_NAME", "UniSelecciones").strip(),
)
