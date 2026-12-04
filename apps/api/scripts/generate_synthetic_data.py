"""Carga entrenamientos sintéticos reproducibles en los tres nodos."""

from __future__ import annotations

import argparse
import os
import random
import secrets
from datetime import datetime, timedelta
from pathlib import Path

import psycopg
from argon2 import PasswordHasher
from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[3]
REGIONS = ("AGS", "JAL", "ZAC")
PORT_KEYS = {
    "AGS": "PG_AGS_PORT",
    "JAL": "PG_JALISCO_PORT",
    "ZAC": "PG_ZACATECAS_PORT",
}
DEFAULT_PORTS = {"AGS": 5432, "JAL": 5433, "ZAC": 5434}
MINIMUM_ROWS = 100_000
TRAINING_MARKER = "SINTETICO ISSUE9"
COACH_HASHER = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)


def _row_count(value: str) -> int:
    try:
        rows = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Debe ser un número entero.") from exc
    if rows < MINIMUM_ROWS:
        raise argparse.ArgumentTypeError("El mínimo para el issue #9 es 100000.")
    return rows


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Genera entrenamientos ficticios reproducibles y los distribuye "
            "entre PostgreSQL AGS, Jalisco y Zacatecas."
        )
    )
    parser.add_argument(
        "--rows",
        type=_row_count,
        default=MINIMUM_ROWS,
        help="cantidad total de filas (mínimo y valor predeterminado: 100000)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20261201,
        help="semilla para repetir los valores sintéticos",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=PROJECT_ROOT / ".env",
        help="archivo local con credenciales PostgreSQL (raíz/.env por omisión)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="conecta a los tres nodos y reemplaza la carga ISSUE9 anterior",
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="elimina únicamente los entrenamientos creados por este generador",
    )
    return parser.parse_args()


def _setting(values: dict[str, str | None], name: str, default: str = "") -> str:
    return os.environ.get(name) or values.get(name) or default


def _connection_settings(env_file: Path) -> dict[str, dict[str, object]]:
    if not env_file.is_file():
        raise RuntimeError(
            f"No existe {env_file}. Copia .env.example a .env y configura "
            "las credenciales locales de PostgreSQL."
        )

    values = dotenv_values(env_file)
    user = _setting(values, "POSTGRES_USER")
    password = _setting(values, "POSTGRES_PASSWORD")
    database = _setting(values, "POSTGRES_DB")
    if not user or not password or not database:
        raise RuntimeError(
            "El archivo .env debe definir POSTGRES_USER, POSTGRES_PASSWORD "
            "y POSTGRES_DB."
        )
    if password.startswith("replace_with_"):
        raise RuntimeError("Configura POSTGRES_PASSWORD con el secreto local real.")

    sslmode = _setting(values, "SYNTHETIC_PG_SSLMODE", "prefer").lower()
    root_certificate = _setting(values, "API_DB_SSLROOTCERT")
    if root_certificate:
        certificate_path = Path(root_certificate)
        if not certificate_path.is_absolute():
            certificate_path = PROJECT_ROOT / certificate_path
        if certificate_path.is_file():
            root_certificate = str(certificate_path.resolve())
        elif sslmode in {"verify-ca", "verify-full"}:
            raise RuntimeError(f"No se encontró el certificado CA: {certificate_path}")
        else:
            root_certificate = ""

    connections: dict[str, dict[str, object]] = {}
    for region in REGIONS:
        port_name = PORT_KEYS[region]
        port_value = _setting(values, port_name, str(DEFAULT_PORTS[region]))
        try:
            port = int(port_value)
        except ValueError as exc:
            raise RuntimeError(f"{port_name} debe ser un puerto numérico.") from exc

        options: dict[str, object] = {
            "host": _setting(values, "SYNTHETIC_PG_HOST", "127.0.0.1"),
            "port": port,
            "dbname": database,
            "user": user,
            "password": password,
            "sslmode": sslmode,
            "connect_timeout": 5,
            "application_name": "uniselecciones-synthetic-issue-9",
        }
        if root_certificate:
            options["sslrootcert"] = root_certificate
        connections[region] = options
    return connections


def _distribution(total: int) -> dict[str, int]:
    quotient, remainder = divmod(total, len(REGIONS))
    return {
        region: quotient + (1 if index < remainder else 0)
        for index, region in enumerate(REGIONS)
    }


def _universities(cursor: psycopg.Cursor, region: str) -> list[int]:
    cursor.execute(
        """
        SELECT id_univ
          FROM uniselecciones.universidad
         WHERE region = %s::uniselecciones.region_universitaria
         ORDER BY id_univ
        """,
        (region,),
    )
    universities = [row[0] for row in cursor.fetchall()]
    if not universities:
        raise RuntimeError(
            f"El nodo {region} no tiene universidades. Aplica "
            "db/06_catalogo_universidades.sql primero."
        )
    return universities


def _available_branch(cursor: psycopg.Cursor, university_id: int) -> str | None:
    for branch in ("M", "F"):
        cursor.execute(
            """
            SELECT 1
              FROM uniselecciones.seleccion
             WHERE id_univ = %s
               AND rama = %s::uniselecciones.rama_seleccion
            """,
            (university_id, branch),
        )
        if cursor.fetchone() is None:
            return branch
    return None


def _synthetic_coach(
    cursor: psycopg.Cursor, region: str, universities: list[int]
) -> tuple[int, int]:
    coach_name = f"Entrenador sintetico ISSUE9 {region}"
    email = f"issue9-coach-{region.lower()}@example.invalid"
    cursor.execute(
        """
        SELECT u.id_usuario, u.id_univ, u.nombre_completo, u.rol::text,
               u.activo, un.region::text
          FROM uniselecciones.usuario AS u
          JOIN uniselecciones.universidad AS un ON un.id_univ = u.id_univ
         WHERE lower(u.correo) = lower(%s)
        """,
        (email,),
    )
    existing = cursor.fetchone()
    if existing is not None:
        user_id, university_id, name, role, active, university_region = existing
        if (
            name != coach_name
            or role != "entrenador"
            or active
            or university_region != region
        ):
            raise RuntimeError(
                f"El correo reservado {email} ya existe con otros datos; "
                "no se modificó."
            )
        return user_id, university_id

    for university_id in universities:
        if _available_branch(cursor, university_id) is not None:
            # Se descarta el secreto aleatorio: la cuenta sintética queda inactiva.
            password_hash = COACH_HASHER.hash(secrets.token_urlsafe(32))
            cursor.execute(
                """
                INSERT INTO uniselecciones.usuario (
                    id_univ, nombre_completo, correo, hash_clave, rol,
                    activo, requiere_cambio_clave
                ) VALUES (%s, %s, %s, %s, 'entrenador', false, true)
                RETURNING id_usuario
                """,
                (university_id, coach_name, email, password_hash),
            )
            return cursor.fetchone()[0], university_id

    raise RuntimeError(
        f"No hay una rama libre en las universidades {region}; "
        "no se sobrescriben selecciones existentes."
    )


def _synthetic_selection(
    cursor: psycopg.Cursor,
    region: str,
    university_id: int,
    coach_id: int,
) -> int:
    selection_name = f"Seleccion sintetica ISSUE9 {region}"
    cursor.execute(
        """
        SELECT id_seleccion, id_entrenador, activa
          FROM uniselecciones.seleccion
         WHERE id_univ = %s AND nombre = %s
        """,
        (university_id, selection_name),
    )
    existing = cursor.fetchone()
    if existing is not None:
        selection_id, existing_coach_id, active = existing
        if existing_coach_id != coach_id or active:
            raise RuntimeError(
                f"La selección reservada {selection_name} ya existe con otros "
                "datos; no se modificó."
            )
        return selection_id

    branch = _available_branch(cursor, university_id)
    if branch is None:
        raise RuntimeError(
            f"No hay una rama libre para {selection_name}; no se sobrescribió "
            "ningún equipo existente."
        )
    cursor.execute(
        """
        INSERT INTO uniselecciones.seleccion (
            id_univ, id_entrenador, rama, nombre, activa
        ) VALUES (%s, %s, %s::uniselecciones.rama_seleccion, %s, false)
        RETURNING id_seleccion
        """,
        (university_id, coach_id, branch, selection_name),
    )
    return cursor.fetchone()[0]


def _synthetic_venue(cursor: psycopg.Cursor, university_id: int, region: str) -> int:
    venue_name = f"Cancha sintetica ISSUE9 {region}"
    venue_type = "Sede de carga sintetica"
    cursor.execute(
        """
        SELECT id_sede, tipo
          FROM uniselecciones.sede
         WHERE id_univ = %s AND nombre = %s
        """,
        (university_id, venue_name),
    )
    existing = cursor.fetchone()
    if existing is not None:
        venue_id, existing_type = existing
        if existing_type != venue_type:
            raise RuntimeError(
                f"La sede reservada {venue_name} ya existe con otro tipo; "
                "no se modificó."
            )
        return venue_id

    cursor.execute(
        """
        INSERT INTO uniselecciones.sede (id_univ, nombre, tipo)
        VALUES (%s, %s, %s)
        RETURNING id_sede
        """,
        (university_id, venue_name, venue_type),
    )
    return cursor.fetchone()[0]


def _prepare_node(cursor: psycopg.Cursor, region: str) -> tuple[int, int]:
    cursor.execute("SELECT to_regclass('uniselecciones.entrenamiento')")
    if cursor.fetchone()[0] is None:
        raise RuntimeError(
            f"El nodo {region} no tiene el esquema. Aplica db/01_esquema.sql, "
            "db/02_logica.sql y db/06_catalogo_universidades.sql primero."
        )
    cursor.execute("SELECT set_config('app.region_nodo', %s, true)", (region,))
    universities = _universities(cursor, region)
    coach_id, university_id = _synthetic_coach(cursor, region, universities)
    selection_id = _synthetic_selection(
        cursor, region, university_id, coach_id
    )
    venue_id = _synthetic_venue(cursor, university_id, region)
    return selection_id, venue_id


def _replace_training_rows(
    cursor: psycopg.Cursor,
    region: str,
    row_count: int,
    selection_id: int,
    venue_id: int,
    seed: int,
) -> int:
    cursor.execute(
        "DELETE FROM uniselecciones.entrenamiento WHERE tipo LIKE %s",
        (f"{TRAINING_MARKER}%",),
    )

    generator = random.Random(seed + REGIONS.index(region) * 1_000_003)
    first_day = datetime(2025, 1, 1)
    session_types = ("tecnico", "fisico", "tactico", "tiro")
    copy_statement = """
        COPY uniselecciones.entrenamiento (
            id_seleccion, id_sede, fecha_hora, tipo, duracion_min
        ) FROM STDIN
    """
    with cursor.copy(copy_statement) as copy:
        for _ in range(row_count):
            scheduled_at = first_day + timedelta(
                minutes=generator.randrange(365 * 24 * 60)
            )
            copy.write_row(
                (
                    selection_id,
                    venue_id,
                    scheduled_at,
                    f"{TRAINING_MARKER} {generator.choice(session_types)}",
                    generator.randrange(45, 121),
                )
            )

    cursor.execute(
        """
        SELECT count(*)
          FROM uniselecciones.entrenamiento
         WHERE tipo LIKE %s
        """,
        (f"{TRAINING_MARKER}%",),
    )
    actual = cursor.fetchone()[0]
    if actual != row_count:
        raise RuntimeError(
            f"El nodo {region} debía conservar {row_count} registros, "
            f"pero se contaron {actual}."
        )
    return actual


def _apply(args: argparse.Namespace, distribution: dict[str, int]) -> None:
    settings = _connection_settings(args.env_file)
    connections: dict[str, psycopg.Connection] = {}
    try:
        for region in REGIONS:
            connections[region] = psycopg.connect(**settings[region])

        results: dict[str, int] = {}
        for region in REGIONS:
            connection = connections[region]
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL search_path TO uniselecciones, public")
                if args.cleanup:
                    cursor.execute(
                        "DELETE FROM uniselecciones.entrenamiento WHERE tipo LIKE %s",
                        (f"{TRAINING_MARKER}%",),
                    )
                    results[region] = cursor.rowcount
                    continue

                selection_id, venue_id = _prepare_node(cursor, region)
                results[region] = _replace_training_rows(
                    cursor,
                    region,
                    distribution[region],
                    selection_id,
                    venue_id,
                    args.seed,
                )

        # Los tres nodos terminan su carga antes de confirmar las transacciones.
        for region in REGIONS:
            connections[region].commit()
    except Exception:
        for connection in connections.values():
            connection.rollback()
        raise
    finally:
        for connection in connections.values():
            connection.close()

    action = "eliminados" if args.cleanup else "cargados"
    for region in REGIONS:
        print(f"{region}: {results[region]:,} registros {action}")
    print(f"Total: {sum(results.values()):,} registros {action}.")
    if not args.cleanup:
        print("Los datos son ficticios; las cuentas y selecciones quedan desactivadas.")


def main() -> int:
    args = _parse_args()
    distribution = _distribution(args.rows)
    if args.cleanup and not args.apply:
        raise SystemExit("La limpieza requiere --apply para confirmar los borrados.")

    if args.cleanup:
        print("Se eliminarán solo filas con el marcador SINTETICO ISSUE9.")
    else:
        print(f"Total planeado: {args.rows:,} entrenamientos sintéticos.")
        for region in REGIONS:
            print(f"{region}: {distribution[region]:,}")

    if not args.apply:
        print("Simulación: la base no fue modificada. Agrega --apply para cargar.")
        return 0

    _apply(args, distribution)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
