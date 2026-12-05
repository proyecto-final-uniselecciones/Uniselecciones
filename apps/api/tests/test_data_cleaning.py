"""Pruebas de lectura, limpieza y escritura de exportaciones JSON/CSV."""

import csv
import json

import pytest

from uniselecciones_api.core.data_cleaning import (
    CsvPlayerExportHandler,
    DataFileError,
    JsonPlayerExportHandler,
    PlayerExportHandler,
    clean_file,
)


def valid_record(**changes):
    record = {
        "id_univ": 1,
        "id_seleccion": 10,
        "seudonimo": "jugador-uno",
        "posicion": "base",
        "numero": 7,
        "disponible": True,
        "region": "AGS",
    }
    return record | changes


def test_export_handlers_inherit_the_typed_abstract_contract():
    assert issubclass(JsonPlayerExportHandler, PlayerExportHandler)
    assert issubclass(CsvPlayerExportHandler, PlayerExportHandler)
    with pytest.raises(TypeError, match="abstract"):
        PlayerExportHandler()


def test_clean_json_normalizes_and_discards_invalid_records(tmp_path):
    source = tmp_path / "players.json"
    destination = tmp_path / "cleaned.json"
    source.write_text(
        json.dumps(
            [
                valid_record(
                    id_univ=" 2 ",
                    seudonimo="  jugador   dos ",
                    posicion=" Ala-pivot ",
                    disponible="sí",
                    region=" jal ",
                    dato_adicional="se descarta",
                ),
                valid_record(numero=120),
            ]
        ),
        encoding="utf-8",
    )

    report = clean_file(source, destination)

    assert report.rows_read == 2
    assert len(report.records) == 1
    assert len(report.rejected) == 1
    assert report.rejected[0].row_number == 2
    assert report.records[0] == {
        "id_univ": 2,
        "id_seleccion": 10,
        "seudonimo": "jugador dos",
        "posicion": "ala_pivot",
        "numero": 7,
        "disponible": True,
        "region": "JAL",
    }
    assert json.loads(destination.read_text(encoding="utf-8")) == list(report.records)
    assert "dato_adicional" not in destination.read_text(encoding="utf-8")


def test_clean_csv_normalizes_and_writes_json(tmp_path):
    source = tmp_path / "players.csv"
    destination = tmp_path / "cleaned.json"
    source.write_text(
        "id_univ,id_seleccion,seudonimo,posicion,numero,disponible,region\n"
        '1,10,"  base uno ",BASE,0,1,ags\n'
        "1,10,,base,7,true,AGS\n",
        encoding="utf-8-sig",
    )

    report = clean_file(source, destination)

    assert report.rows_read == 2
    assert len(report.records) == 1
    assert report.rejected[0].row_number == 3
    assert json.loads(destination.read_text(encoding="utf-8"))[0]["disponible"] is True


def test_clean_json_to_csv_writes_headers_and_boolean(tmp_path):
    source = tmp_path / "players.json"
    destination = tmp_path / "cleaned.csv"
    source.write_text(json.dumps([valid_record(disponible=False)]), encoding="utf-8")

    report = clean_file(source, destination)

    with destination.open("r", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(report.records) == 1
    assert rows[0]["disponible"] == "False"
    assert rows[0]["numero"] == "7"


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"id_univ": True}, "id_univ debe ser un entero."),
        ({"seudonimo": 99}, "seudonimo debe ser texto."),
        ({"posicion": "entrenador"}, "posicion no pertenece"),
        ({"disponible": "quizás"}, "disponible debe ser un booleano"),
        ({"region": "NAY"}, "region debe ser AGS, JAL o ZAC."),
        ({"id_seleccion": None}, "id_seleccion debe ser un entero."),
    ],
)
def test_invalid_types_and_catalog_values_are_rejected(tmp_path, changes, reason):
    source = tmp_path / "invalid-records.json"
    destination = tmp_path / "cleaned.json"
    source.write_text(json.dumps([valid_record(**changes)]), encoding="utf-8")

    report = clean_file(source, destination)

    assert report.rows_read == 1
    assert report.records == ()
    assert reason in report.rejected[0].reason
    assert json.loads(destination.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("extension", ["json", "csv"])
def test_empty_input_writes_empty_output_without_crashing(tmp_path, extension):
    source = tmp_path / f"empty.{extension}"
    destination = tmp_path / f"cleaned.{extension}"
    source.write_text("", encoding="utf-8")

    report = clean_file(source, destination)

    assert report.rows_read == 0
    assert report.records == ()
    assert report.rejected == ()
    if extension == "json":
        assert json.loads(destination.read_text(encoding="utf-8")) == []
    else:
        assert destination.read_text(encoding="utf-8").startswith("id_univ,")


def test_invalid_json_reports_error_and_does_not_create_output(tmp_path):
    source = tmp_path / "invalid.json"
    destination = tmp_path / "cleaned.json"
    source.write_text("[not-json", encoding="utf-8")

    with pytest.raises(DataFileError, match="JSON válido"):
        clean_file(source, destination)

    assert not destination.exists()


def test_csv_with_missing_required_columns_is_rejected(tmp_path):
    source = tmp_path / "missing.csv"
    destination = tmp_path / "cleaned.csv"
    source.write_text("seudonimo,region\nuno,AGS\n", encoding="utf-8")

    with pytest.raises(DataFileError, match="Faltan columnas requeridas"):
        clean_file(source, destination)

    assert not destination.exists()


def test_malformed_csv_reports_error_without_writing_partial_output(tmp_path):
    source = tmp_path / "malformed.csv"
    destination = tmp_path / "cleaned.csv"
    source.write_text(
        "id_univ,id_seleccion,seudonimo,posicion,numero,disponible,region\n"
        '1,10,"quoted,base,7,true,AGS\n',
        encoding="utf-8",
    )

    with pytest.raises(DataFileError, match="CSV válido"):
        clean_file(source, destination)

    assert not destination.exists()


def test_extra_csv_fields_are_discarded_as_a_malformed_row(tmp_path):
    source = tmp_path / "extra.csv"
    destination = tmp_path / "cleaned.csv"
    source.write_text(
        "id_univ,id_seleccion,seudonimo,posicion,numero,disponible,region\n"
        "1,10,uno,base,7,true,AGS,extra\n",
        encoding="utf-8",
    )

    report = clean_file(source, destination)

    assert report.rows_read == 1
    assert report.records == ()
    assert report.rejected[0].reason.startswith("la fila tiene más campos")


def test_input_and_output_must_be_different(tmp_path):
    source = tmp_path / "players.json"
    source.write_text("[]", encoding="utf-8")

    with pytest.raises(DataFileError, match="distinta"):
        clean_file(source, source)
