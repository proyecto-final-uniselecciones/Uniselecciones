"""Limpia exportaciones sintéticas o seudonimizadas CSV/JSON."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from uniselecciones_api.core.data_cleaning import DataFileError, clean_file


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Valida y normaliza una exportación de jugadores en CSV o JSON. "
            "No consulta ni modifica PostgreSQL."
        )
    )
    parser.add_argument("entrada", type=Path, help="archivo .csv o .json")
    parser.add_argument("salida", type=Path, help="archivo .csv o .json de destino")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        report = clean_file(args.entrada, args.salida)
    except (DataFileError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(
        f"Leídos: {report.rows_read}; válidos: {len(report.records)}; "
        f"descartados: {len(report.rejected)}; salida: {args.salida}"
    )
    for rejected in report.rejected:
        print(f"Fila {rejected.row_number} descartada: {rejected.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
