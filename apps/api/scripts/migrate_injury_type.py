"""Cifra la columna lesion.tipo del nodo AGS de forma transaccional."""

import argparse
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value.startswith("replace_with_"):
        raise RuntimeError(f"Falta configurar {name} en .env.")
    return value


def build_connection_string() -> tuple[str, str]:
    region = required_env("APP_REGION_NODO").upper()
    if region != "AGS":
        raise RuntimeError(
            "Esta migración está limitada al nodo AGS. Revisa APP_REGION_NODO."
        )

    crypto_key = required_env("APP_CRIPTO_KEY")
    if len(crypto_key) < 64 or any(c.isspace() for c in crypto_key):
        raise RuntimeError("APP_CRIPTO_KEY no cumple el formato esperado.")

    sslmode = os.getenv("API_DB_SSLMODE", "verify-full").strip().lower()
    if sslmode != "verify-full":
        raise RuntimeError("La migración requiere API_DB_SSLMODE=verify-full.")

    ca_path = Path(required_env("API_DB_SSLROOTCERT"))
    if not ca_path.is_absolute():
        ca_path = PROJECT_ROOT / ca_path
    ca_path = ca_path.resolve()

    if not ca_path.is_file():
        raise RuntimeError("No se encontró el certificado CA configurado.")

    connection_string = make_conninfo(
        host=os.getenv("API_DB_HOST", "127.0.0.1"),
        port=os.getenv("PG_AGS_PORT", "5435"),
        user=required_env("POSTGRES_USER"),
        password=required_env("POSTGRES_PASSWORD"),
        dbname=os.getenv("POSTGRES_DB", "uniselecciones"),
        connect_timeout=5,
        sslmode=sslmode,
        sslrootcert=str(ca_path),
    )
    return connection_string, crypto_key


def inspect_database(cursor) -> tuple[str, int]:
    cursor.execute(
        """
        SELECT current_database(),
               current_user,
               role.rolsuper,
               owner.rolname
          FROM pg_class AS relation
          JOIN pg_namespace AS namespace
            ON namespace.oid = relation.relnamespace
          JOIN pg_roles AS role
            ON role.rolname = current_user
          JOIN pg_roles AS owner
            ON owner.oid = relation.relowner
         WHERE namespace.nspname = 'uniselecciones'
           AND relation.relname = 'lesion'
           AND relation.relkind = 'r'
        """
    )
    permissions = cursor.fetchone()

    if permissions is None:
        raise RuntimeError("No se encontró la tabla uniselecciones.lesion.")

    database, current_user, is_superuser, table_owner = permissions

    if database != os.getenv("POSTGRES_DB", "uniselecciones"):
        raise RuntimeError("La conexión llegó a una base de datos inesperada.")

    if not is_superuser and current_user != table_owner:
        raise RuntimeError(
            "La cuenta conectada no es superusuario ni propietaria de lesion."
        )

    cursor.execute(
        """
        SELECT data_type
          FROM information_schema.columns
         WHERE table_schema = 'uniselecciones'
           AND table_name = 'lesion'
           AND column_name = 'tipo'
        """
    )
    result = cursor.fetchone()

    if result is None:
        raise RuntimeError("No se encontró la columna lesion.tipo.")

    column_type = result[0]

    cursor.execute("SELECT count(*) FROM uniselecciones.lesion")
    row_count = cursor.fetchone()[0]

    return column_type, row_count


def verify_encrypted_data(cursor, expected_count: int) -> None:
    cursor.execute(
        """
        SELECT count(*)
          FROM (
              SELECT uniselecciones.fn_descifrar(tipo) AS texto
                FROM uniselecciones.lesion
          ) AS decrypted
         WHERE texto IS NULL
            OR btrim(texto) = ''
            OR char_length(texto) > 100
        """
    )
    invalid_count = cursor.fetchone()[0]

    cursor.execute("SELECT count(*) FROM uniselecciones.lesion")
    actual_count = cursor.fetchone()[0]

    if actual_count != expected_count:
        raise RuntimeError("Cambió la cantidad de registros durante la migración.")

    if invalid_count:
        raise RuntimeError(
            f"Se encontraron {invalid_count} registros que no superaron "
            "la validación de descifrado."
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migración de cifrado de lesion.tipo en AGS."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Aplicar la migración. Sin esta opción solo verifica.",
    )
    args = parser.parse_args()

    connection_string, crypto_key = build_connection_string()

    with psycopg.connect(connection_string) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.cripto_key', %s, true)",
                (crypto_key,),
            )

            column_type, row_count = inspect_database(cursor)

            print(f"Base de datos: {os.getenv('POSTGRES_DB', 'uniselecciones')}")
            print(f"Columna lesion.tipo: {column_type}")
            print(f"Registros de lesiones: {row_count}")

            if column_type not in {"character varying", "bytea"}:
                raise RuntimeError(f"Tipo de columna no esperado: {column_type}.")

            if not args.apply:
                print("Verificación terminada. No se modificó la base de datos.")
                print("Para aplicar la migración utiliza --apply.")
                return 0

            cursor.execute("LOCK TABLE uniselecciones.lesion IN ACCESS EXCLUSIVE MODE")

            if column_type == "character varying":
                cursor.execute(
                    """
                    ALTER TABLE uniselecciones.lesion
                    DROP CONSTRAINT IF EXISTS lesion_tipo_check
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE uniselecciones.lesion
                    ALTER COLUMN tipo TYPE bytea
                    USING uniselecciones.fn_cifrar(tipo::text)
                    """
                )

            cursor.execute(
                """
                ALTER TABLE uniselecciones.lesion
                DROP CONSTRAINT IF EXISTS lesion_tipo_check
                """
            )
            cursor.execute(
                """
                ALTER TABLE uniselecciones.lesion
                ADD CONSTRAINT lesion_tipo_check
                CHECK (octet_length(tipo) > 0)
                """
            )

            verify_encrypted_data(cursor, row_count)

            print("Migración aplicada y verificada correctamente.")
            print(f"Registros conservados: {row_count}")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (psycopg.Error, RuntimeError, ValueError) as error:
        print(f"Error en la migración: {error}", file=sys.stderr)
        sys.exit(1)
