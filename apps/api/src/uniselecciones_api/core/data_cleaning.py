"""Lectura, normalización y exportación de archivos de jugadores anonimizados."""

from __future__ import annotations

import csv
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

FIELDS = (
    "id_univ",
    "id_seleccion",
    "seudonimo",
    "posicion",
    "numero",
    "disponible",
    "region",
)
POSITIONS = {"base", "escolta", "alero", "ala_pivot", "pivot"}
REGIONS = {"AGS", "JAL", "ZAC"}
TRUE_VALUES = {"1", "true", "si", "sí"}
FALSE_VALUES = {"0", "false", "no"}


class DataFileError(ValueError):
    """El archivo de entrada no tiene un formato o estructura válida."""


@dataclass(frozen=True, slots=True)
class RejectedRow:
    """Ubicación y causa de descarte sin repetir datos de la fila."""

    row_number: int
    reason: str


@dataclass(frozen=True, slots=True)
class CleaningReport:
    """Resultado de limpiar un archivo sin modificar la base de datos."""

    rows_read: int
    records: tuple[dict[str, Any], ...]
    rejected: tuple[RejectedRow, ...]


def _read_json(source: Path) -> list[tuple[int, Any]]:
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as file:
            contents = file.read()
            if not contents.strip():
                return []
            file.seek(0)
            payload = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise DataFileError(f"No se pudo leer JSON válido: {error}") from None

    if not isinstance(payload, list):
        raise DataFileError("El JSON debe contener una lista de registros.")
    return list(enumerate(payload, start=1))


def _read_csv(source: Path) -> list[tuple[int, Any]]:
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            headers = reader.fieldnames
            if headers is None:
                return []

            normalized_headers = [header.strip().lower() for header in headers]
            if len(normalized_headers) != len(set(normalized_headers)):
                raise DataFileError("El CSV tiene encabezados repetidos.")

            missing = sorted(set(FIELDS) - set(normalized_headers))
            if missing:
                raise DataFileError(
                    "Faltan columnas requeridas: " + ", ".join(missing) + "."
                )

            rows: list[tuple[int, Any]] = []
            for row_number, row in enumerate(reader, start=2):
                normalized = {
                    key.strip().lower(): value
                    for key, value in row.items()
                    if key is not None
                }
                if row.get(None):
                    normalized["__columnas_extra__"] = row[None]
                rows.append((row_number, normalized))
            return rows
    except DataFileError:
        raise
    except (OSError, UnicodeError, csv.Error) as error:
        raise DataFileError(f"No se pudo leer un CSV válido: {error}") from None


def _integer(value: Any, field: str, minimum: int, maximum: int | None = None) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} debe ser un entero.")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and value.strip().isdecimal():
        result = int(value.strip())
    else:
        raise ValueError(f"{field} debe ser un entero.")

    if result < minimum or (maximum is not None and result > maximum):
        if maximum is None:
            raise ValueError(f"{field} debe ser mayor o igual a {minimum}.")
        raise ValueError(f"{field} debe estar entre {minimum} y {maximum}.")
    return result


def _boolean(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in TRUE_VALUES:
            return True
        if normalized in FALSE_VALUES:
            return False
    raise ValueError("disponible debe ser un booleano o sí/no, true/false, 1/0.")


def _clean_record(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("la fila debe ser un objeto con columnas nombradas.")
    if "__columnas_extra__" in value:
        raise ValueError("la fila tiene más campos que los encabezados del CSV.")

    raw_pseudonym = value.get("seudonimo")
    if not isinstance(raw_pseudonym, str):
        raise ValueError("seudonimo debe ser texto.")
    pseudonym = " ".join(raw_pseudonym.split())
    if not pseudonym:
        raise ValueError("seudonimo no puede estar vacío.")

    raw_position = value.get("posicion")
    if not isinstance(raw_position, str):
        raise ValueError("posicion debe ser texto.")
    position = raw_position.strip().casefold().replace("-", "_").replace(" ", "_")
    if position not in POSITIONS:
        raise ValueError("posicion no pertenece al catálogo de baloncesto.")

    raw_region = value.get("region")
    if not isinstance(raw_region, str):
        raise ValueError("region debe ser texto.")
    region = raw_region.strip().upper()
    if region not in REGIONS:
        raise ValueError("region debe ser AGS, JAL o ZAC.")

    return {
        "id_univ": _integer(value.get("id_univ"), "id_univ", 1),
        "id_seleccion": _integer(value.get("id_seleccion"), "id_seleccion", 1),
        "seudonimo": pseudonym,
        "posicion": position,
        "numero": _integer(value.get("numero"), "numero", 0, 99),
        "disponible": _boolean(value.get("disponible")),
        "region": region,
    }


def _normalize_frame(
    rows: list[tuple[int, Any]],
) -> tuple[pd.DataFrame, tuple[int, ...], tuple[bool, ...]]:
    """Normaliza campos de texto en bloque y conserva metadatos de cada fila."""
    row_numbers = tuple(row_number for row_number, _ in rows)
    mapping_flags = tuple(isinstance(value, dict) for _, value in rows)
    records = [value if isinstance(value, dict) else {} for _, value in rows]
    frame = pd.DataFrame.from_records(records).astype(object)

    normalizers = {
        "seudonimo": lambda values: values.str.split().str.join(" "),
        "posicion": lambda values: (
            values.str.strip()
            .str.lower()
            .str.replace("-", "_", regex=False)
            .str.replace(r"\s+", "_", regex=True)
        ),
        "region": lambda values: values.str.strip().str.upper(),
    }
    for column, normalize in normalizers.items():
        if column not in frame:
            continue

        is_text = frame[column].map(lambda value: isinstance(value, str))
        if not is_text.any():
            continue

        text_values = frame.loc[is_text, column].astype("string")
        frame.loc[is_text, column] = normalize(text_values).astype(object)

    return frame, row_numbers, mapping_flags


def _write_json(destination: Path, records: tuple[dict[str, Any], ...]) -> None:
    with destination.open("w", encoding="utf-8", newline="") as file:
        json.dump(records, file, ensure_ascii=False, indent=2)
        file.write("\n")


def _write_csv(destination: Path, records: tuple[dict[str, Any], ...]) -> None:
    with destination.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


class PlayerExportHandler(ABC):
    """Contrato común para leer y escribir una exportación de jugadores."""

    @abstractmethod
    def read(self, source: Path) -> list[tuple[int, Any]]:
        """Devuelve filas con su número de origen para limpiar y reportar."""

    @abstractmethod
    def write(
        self,
        destination: Path,
        records: tuple[dict[str, Any], ...],
    ) -> None:
        """Escribe los registros validados en el formato implementado."""


class JsonPlayerExportHandler(PlayerExportHandler):
    """Lee y escribe listas JSON de jugadores."""

    def read(self, source: Path) -> list[tuple[int, Any]]:
        return _read_json(source)

    def write(
        self,
        destination: Path,
        records: tuple[dict[str, Any], ...],
    ) -> None:
        _write_json(destination, records)


class CsvPlayerExportHandler(PlayerExportHandler):
    """Lee y escribe filas CSV de jugadores."""

    def read(self, source: Path) -> list[tuple[int, Any]]:
        return _read_csv(source)

    def write(
        self,
        destination: Path,
        records: tuple[dict[str, Any], ...],
    ) -> None:
        _write_csv(destination, records)


PLAYER_EXPORT_HANDLERS: dict[str, type[PlayerExportHandler]] = {
    ".json": JsonPlayerExportHandler,
    ".csv": CsvPlayerExportHandler,
}


def _handler_for(path: Path) -> PlayerExportHandler:
    try:
        handler_type = PLAYER_EXPORT_HANDLERS[path.suffix.casefold()]
    except KeyError:
        raise DataFileError("El archivo debe tener extensión .json o .csv.") from None
    return handler_type()


def clean_file(input_path: Path, output_path: Path) -> CleaningReport:
    """Limpia un CSV o JSON y escribe el resultado en el formato de salida."""
    source = input_path.expanduser()
    destination = output_path.expanduser()
    reader = _handler_for(source)
    writer = _handler_for(destination)
    if source.resolve() == destination.resolve():
        raise DataFileError("La salida debe ser distinta del archivo de entrada.")
    if not source.is_file():
        raise DataFileError(f"No existe el archivo de entrada: {source}")

    rows = reader.read(source)
    frame, row_numbers, mapping_flags = _normalize_frame(rows)
    accepted: list[dict[str, Any]] = []
    rejected: list[RejectedRow] = []
    for index, row_number in enumerate(row_numbers):
        if not mapping_flags[index]:
            rejected.append(
                RejectedRow(
                    row_number=row_number,
                    reason="la fila debe ser un objeto con columnas nombradas.",
                )
            )
            continue

        try:
            accepted.append(_clean_record(frame.iloc[index].to_dict()))
        except ValueError as error:
            rejected.append(RejectedRow(row_number=row_number, reason=str(error)))

    records = tuple(accepted)
    destination.parent.mkdir(parents=True, exist_ok=True)
    writer.write(destination, records)

    return CleaningReport(
        rows_read=len(rows),
        records=records,
        rejected=tuple(rejected),
    )
