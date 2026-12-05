#!/usr/bin/env python3
"""Comprobaciones operativas y respaldo lógico de PostgreSQL en Docker Compose."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
POSTGRES_IMAGE = "postgres:16"
REGIONS = {
    "ags": ("pg_ags", "pg_ags_standby"),
    "jalisco": ("pg_jalisco", "pg_jalisco_standby"),
    "zacatecas": ("pg_zacatecas", "pg_zacatecas_standby"),
}
COUNT_TABLES_SQL = """
SELECT format(
    'SELECT %L, count(*)::bigint FROM %I.%I',
    schemaname || '.' || tablename,
    schemaname,
    tablename
)
FROM pg_tables
WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
ORDER BY schemaname, tablename
\\gexec
"""


class OperationsError(RuntimeError):
    """Error operativo que puede mostrarse sin un traceback de Python."""


def _environment_file_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", maxsplit=1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _compose_context(args: argparse.Namespace) -> tuple[list[str], set[str], str, str]:
    env_file = Path(args.env_file).expanduser()
    if not env_file.is_absolute():
        env_file = (Path.cwd() / env_file).resolve()
    if not env_file.is_file():
        raise OperationsError(
            f"No existe {env_file}. Crea .env a partir de .env.example "
            "y configura las credenciales locales."
        )

    env_values = _environment_file_values(env_file)
    project_name = (
        args.project_name
        or os.environ.get("COMPOSE_PROJECT_NAME")
        or env_values.get("COMPOSE_PROJECT_NAME")
        or ROOT.name.lower().replace("_", "-")
    )
    database_user = os.environ.get("POSTGRES_USER") or env_values.get("POSTGRES_USER")
    database_name = os.environ.get("POSTGRES_DB") or env_values.get("POSTGRES_DB")
    if not database_user or not database_name:
        raise OperationsError(
            "Define POSTGRES_USER y POSTGRES_DB en el archivo de entorno."
        )

    compose = [
        "docker",
        "compose",
        "--project-name",
        project_name,
        "--env-file",
        str(env_file),
        "--profile",
        args.profile,
        "-f",
        str(ROOT / "docker-compose.yml"),
        "-f",
        str(ROOT / "docker-compose.ha.yml"),
    ]
    running_result = _run([*compose, "ps", "--services", "--filter", "status=running"])
    running_services = set(running_result.stdout.splitlines())
    return compose, running_services, database_user, database_name


def _run(
    command: list[str],
    *,
    input_text: str | None = None,
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            input=input_text,
            capture_output=True,
            check=False,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as error:
        raise OperationsError(
            "No se encontró Docker. Inicia Docker Desktop y vuelve a intentarlo."
        ) from error
    except subprocess.TimeoutExpired as error:
        raise OperationsError(
            f"El comando excedió el límite de {timeout} segundos."
        ) from error

    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise OperationsError(detail or f"Falló el comando: {command[0]}")
    return result


def _compose_sql(
    compose: list[str], service: str, sql: str, database_user: str, database_name: str
) -> list[str]:
    command = (
        'exec psql -X -q -A -t -F "|" -v ON_ERROR_STOP=1 '
        f'-U "{database_user}" -d "{database_name}" -c "$1"'
    )
    return [
        *compose,
        "exec",
        "-T",
        service,
        "sh",
        "-ec",
        command,
        "postgres-operations",
        sql,
    ]


def _table_row_counts(
    compose: list[str], service: str, database_user: str, database_name: str
) -> dict[str, int]:
    command = (
        'exec psql -X -q -A -t -F "|" -v ON_ERROR_STOP=1 '
        f'-U "{database_user}" -d "{database_name}"'
    )
    result = _run(
        [*compose, "exec", "-T", service, "sh", "-ec", command],
        input_text=COUNT_TABLES_SQL,
    )
    counts: dict[str, int] = {}
    for line in result.stdout.splitlines():
        if "|" not in line:
            continue
        table, count = line.rsplit("|", maxsplit=1)
        try:
            counts[table] = int(count)
        except ValueError as error:
            raise OperationsError(
                f"Conteo inválido devuelto para {table!r}."
            ) from error
    return counts


def check_status(args: argparse.Namespace) -> int:
    compose, running, database_user, database_name = _compose_context(args)
    regions = REGIONS if args.region == "all" else {args.region: REGIONS[args.region]}
    failed = False

    for region, (primary, standby) in regions.items():
        print(f"[{region.upper()}]")
        if primary not in running:
            print(f"  ERROR: primario {primary} no está en ejecución.")
            failed = True
            continue

        try:
            role_result = _run(
                _compose_sql(
                    compose,
                    primary,
                    "SELECT CASE WHEN pg_is_in_recovery() "
                    "THEN 'standby' ELSE 'primary' END || '|' || current_database();",
                    database_user,
                    database_name,
                )
            )
            role, active_database = role_result.stdout.strip().split("|", maxsplit=1)
        except (OperationsError, ValueError) as error:
            print(f"  ERROR: no se pudo consultar {primary}: {error}")
            failed = True
            continue

        if role != "primary":
            print(f"  ERROR: {primary} responde como {role}, se esperaba primary.")
            failed = True
        else:
            print(f"  Primario {primary}: DISPONIBLE ({active_database}).")

        if standby not in running:
            print(
                f"  ERROR: réplica {standby} no está en ejecución; "
                "no se puede validar el rezago."
            )
            failed = True
            continue

        replication_sql = """
SELECT application_name, state, sync_state,
       COALESCE(pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn)::bigint::text, 'n/d'),
       COALESCE(round(EXTRACT(EPOCH FROM replay_lag)::numeric, 3)::text, 'n/d')
FROM pg_stat_replication
ORDER BY application_name;
"""
        try:
            replication_result = _run(
                _compose_sql(
                    compose, primary, replication_sql, database_user, database_name
                )
            )
        except OperationsError as error:
            print(f"  ERROR: no se pudo leer pg_stat_replication: {error}")
            failed = True
            continue

        replication_rows = [
            row.split("|")
            for row in replication_result.stdout.splitlines()
            if row.strip()
        ]
        if not replication_rows:
            print("  ERROR: el primario no reporta réplicas conectadas.")
            failed = True
            continue

        expected_application = standby.removeprefix("pg_")
        if not any(row[0] == expected_application for row in replication_rows if row):
            print(
                f"  ERROR: el primario no reporta la réplica esperada "
                f"{expected_application}."
            )
            failed = True

        for row in replication_rows:
            if len(row) != 5:
                print("  ERROR: respuesta inesperada en pg_stat_replication.")
                failed = True
                continue
            application, state, sync_state, lag_bytes, lag_seconds = row
            healthy = (
                application == expected_application
                and state == "streaming"
                and sync_state == "sync"
            )
            level = "OK" if healthy else "ERROR"
            print(
                f"  Réplica {application}: {level}; estado={state}, "
                f"sync={sync_state}, rezago={lag_bytes} bytes, "
                f"último replay lag={lag_seconds} s."
            )
            failed = failed or not healthy

        try:
            standby_result = _run(
                _compose_sql(
                    compose,
                    standby,
                    "SELECT CASE WHEN pg_is_in_recovery() "
                    "THEN 'standby' ELSE 'primary' END || '|' || "
                    "COALESCE(pg_last_wal_receive_lsn()::text, 'n/d') || '|' || "
                    "COALESCE(pg_last_wal_replay_lsn()::text, 'n/d') || '|' || "
                    "COALESCE(pg_wal_lsn_diff(pg_last_wal_receive_lsn(), "
                    "pg_last_wal_replay_lsn())::bigint::text, 'n/d');",
                    database_user,
                    database_name,
                )
            )
            replica_role, received_lsn, replayed_lsn, standby_lag = (
                standby_result.stdout.strip().split("|", maxsplit=3)
            )
            replica_ok = replica_role == "standby" and standby_lag not in {"n/d", ""}
            level = "OK" if replica_ok else "ERROR"
            print(
                f"  Standby {standby}: {level}; rol={replica_role}, "
                f"recibido={received_lsn}, aplicado={replayed_lsn}, "
                f"rezago={standby_lag} bytes."
            )
            failed = failed or not replica_ok
        except (OperationsError, ValueError) as error:
            print(f"  ERROR: no se pudo validar {standby}: {error}")
            failed = True

    return 1 if failed else 0


def _private_file(path: Path, content: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(args: argparse.Namespace) -> int:
    compose, running, database_user, database_name = _compose_context(args)
    primary = REGIONS[args.region][0]
    if primary not in running:
        raise OperationsError(f"El primario {primary} no está en ejecución.")

    output_dir = Path(args.output_dir).expanduser()
    if not output_dir.is_absolute():
        output_dir = (Path.cwd() / output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    archive = output_dir / f"uniselecciones-{args.region}-{stamp}.dump"
    manifest = archive.with_suffix(archive.suffix + ".json")

    counts_before = _table_row_counts(compose, primary, database_user, database_name)
    command = (
        "exec pg_dump --no-password --format=custom --compress=6 "
        '--username "$POSTGRES_USER" --dbname "$POSTGRES_DB"'
    )
    dump_command = [
        *compose,
        "exec",
        "-T",
        primary,
        "sh",
        "-ec",
        command,
    ]
    archive_created = False
    manifest_created = False
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        descriptor = os.open(archive, flags, 0o600)
        archive_created = True
        with os.fdopen(descriptor, "wb") as handle:
            try:
                result = subprocess.run(
                    dump_command,
                    cwd=ROOT,
                    check=False,
                    stdout=handle,
                    stderr=subprocess.PIPE,
                    timeout=900,
                )
            except FileNotFoundError as error:
                raise OperationsError("No se encontró Docker.") from error
            except subprocess.TimeoutExpired as error:
                raise OperationsError(
                    "pg_dump excedió el límite de 15 minutos."
                ) from error
            if result.returncode:
                detail = result.stderr.decode("utf-8", errors="replace").strip()
                raise OperationsError(detail or "pg_dump terminó con error.")
            handle.flush()
            os.fsync(handle.fileno())

        counts_after = _table_row_counts(compose, primary, database_user, database_name)
        if counts_before != counts_after:
            raise OperationsError(
                "Los conteos de filas cambiaron durante el respaldo. "
                "Se elimina el archivo parcial; reintenta con las escrituras pausadas."
            )
        if archive.stat().st_size == 0:
            raise OperationsError("pg_dump produjo un archivo vacío.")

        payload = {
            "format_version": 1,
            "region": args.region,
            "database": database_name,
            "created_at_utc": datetime.now(UTC).isoformat(),
            "archive": archive.name,
            "archive_size_bytes": archive.stat().st_size,
            "archive_sha256": _sha256(archive),
            "table_row_counts": counts_before,
            "total_rows": sum(counts_before.values()),
        }
        manifest_content = (
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
        _private_file(manifest, manifest_content)
        manifest_created = True
    except (OSError, OperationsError):
        if archive_created:
            archive.unlink(missing_ok=True)
        if manifest_created:
            manifest.unlink(missing_ok=True)
        raise

    print(f"Respaldo creado: {archive}")
    print(f"Manifiesto de verificación: {manifest}")
    total_rows = sum(counts_before.values())
    print(f"Tablas: {len(counts_before)}; filas registradas: {total_rows}.")
    print("El manifiesto contiene conteos y SHA-256, no valores de las filas.")
    return 0


def _restore_counts(container: str) -> dict[str, int]:
    command = [
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-X",
        "-q",
        "-A",
        "-t",
        "-F",
        "|",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "restore",
        "-d",
        "restore_validation",
    ]
    result = _run(command, input_text=COUNT_TABLES_SQL)
    counts: dict[str, int] = {}
    for line in result.stdout.splitlines():
        if "|" not in line:
            continue
        table, count = line.rsplit("|", maxsplit=1)
        try:
            counts[table] = int(count)
        except ValueError as error:
            raise OperationsError(
                f"Conteo restaurado inválido para {table!r}."
            ) from error
    return counts


def verify_backup(args: argparse.Namespace) -> int:
    archive = Path(args.archive).expanduser().resolve()
    manifest = (
        Path(args.manifest).expanduser().resolve()
        if args.manifest
        else archive.with_suffix(archive.suffix + ".json")
    )
    if not archive.is_file() or not manifest.is_file():
        raise OperationsError("No se encontró el respaldo o su manifiesto JSON.")
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        expected_counts = {
            str(table): int(count)
            for table, count in payload["table_row_counts"].items()
        }
        expected_hash = str(payload["archive_sha256"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise OperationsError(
            "El manifiesto está incompleto o no es JSON válido."
        ) from error

    if payload.get("format_version") != 1:
        raise OperationsError("Versión de manifiesto no compatible.")
    if payload.get("archive") != archive.name:
        raise OperationsError("El manifiesto corresponde a otro archivo de respaldo.")
    if payload.get("archive_size_bytes") != archive.stat().st_size:
        raise OperationsError("El tamaño del respaldo no coincide con el manifiesto.")
    if _sha256(archive) != expected_hash:
        raise OperationsError("El SHA-256 del respaldo no coincide con el manifiesto.")

    container = f"uniselecciones-restore-check-{uuid4().hex[:12]}"
    created = False
    try:
        _run(
            [
                "docker",
                "run",
                "--detach",
                "--rm",
                "--name",
                container,
                "--network",
                "none",
                "--tmpfs",
                "/var/lib/postgresql/data:rw,size=1g",
                "--env",
                "POSTGRES_USER=restore",
                "--env",
                "POSTGRES_DB=restore_validation",
                "--env",
                "POSTGRES_HOST_AUTH_METHOD=trust",
                POSTGRES_IMAGE,
            ],
            timeout=120,
        )
        created = True
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            ready = subprocess.run(
                [
                    "docker",
                    "exec",
                    container,
                    "pg_isready",
                    "-U",
                    "restore",
                    "-d",
                    "restore_validation",
                ],
                capture_output=True,
                check=False,
                text=True,
                timeout=10,
            )
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise OperationsError("PostgreSQL temporal no estuvo listo en 90 segundos.")

        _run(["docker", "cp", str(archive), f"{container}:/tmp/backup.dump"])
        _run(
            [
                "docker",
                "exec",
                container,
                "pg_restore",
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--username=restore",
                "--dbname=restore_validation",
                "/tmp/backup.dump",
            ],
            timeout=900,
        )
        actual_counts = _restore_counts(container)
        if actual_counts != expected_counts:
            missing = sorted(set(expected_counts) - set(actual_counts))
            unexpected = sorted(set(actual_counts) - set(expected_counts))
            mismatched = sorted(
                table
                for table in set(expected_counts) & set(actual_counts)
                if expected_counts[table] != actual_counts[table]
            )
            raise OperationsError(
                "La restauración no coincide con el manifiesto. "
                f"Faltantes={missing}; inesperadas={unexpected}; "
                f"conteos distintos={mismatched}."
            )
    finally:
        if created:
            subprocess.run(
                ["docker", "rm", "--force", container],
                capture_output=True,
                check=False,
                text=True,
                timeout=30,
            )

    print("Restauración verificada en un contenedor temporal aislado.")
    print(
        "La restauración no se conectó a la red ni escribió en los nodos de desarrollo."
    )
    print(
        f"Tablas comprobadas: {len(expected_counts)}; filas: "
        f"{sum(expected_counts.values())}."
    )
    print("SHA-256 y conteos de cada tabla coinciden con el manifiesto.")
    return 0


def _add_compose_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--env-file",
        type=Path,
        default=ROOT / ".env",
        help="Archivo de entorno Compose; por defecto, .env en la raíz.",
    )
    parser.add_argument(
        "--project-name",
        help="Nombre del proyecto Compose; por defecto se deriva de la carpeta raíz.",
    )
    parser.add_argument(
        "--profile",
        choices=("local", "ags", "jalisco", "zacatecas"),
        default="local",
        help="Perfil regional de Compose (por defecto: local).",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    status = commands.add_parser(
        "status", help="Comprueba primario, standby y rezago WAL."
    )
    _add_compose_options(status)
    status.add_argument(
        "--region", choices=(*REGIONS, "all"), default="all", help="Región a consultar."
    )
    status.set_defaults(handler=check_status)

    backup = commands.add_parser("backup", help="Crea un dump custom y su manifiesto.")
    _add_compose_options(backup)
    backup.add_argument("--region", choices=tuple(REGIONS), required=True)
    backup.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "backups" / "postgres",
        help="Destino local de los archivos; por defecto backups/postgres/.",
    )
    backup.set_defaults(handler=create_backup)

    verify = commands.add_parser(
        "verify", help="Restaura un dump en PostgreSQL temporal, aislado y desechable."
    )
    verify.add_argument(
        "--archive", type=Path, required=True, help="Archivo .dump a verificar."
    )
    verify.add_argument(
        "--manifest", type=Path, help="JSON lateral; por defecto se deriva del dump."
    )
    verify.set_defaults(handler=verify_backup)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return args.handler(args)
    except (OperationsError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
