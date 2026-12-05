import psycopg
import pytest

from uniselecciones_api.core import regional_queries as regional


def player(university_id, selection_id, pseudonym, region, node):
    return {
        "id_univ": university_id,
        "id_seleccion": selection_id,
        "seudonimo": pseudonym,
        "posicion": "base",
        "numero": 7,
        "disponible": True,
        "region": region,
        "nodo": node,
    }


def test_fetch_all_regional_players_combines_three_regions(monkeypatch):
    data = {
        "AGS": [player(1, 10, "jugador-ags", "AGS", "pg_ags")],
        "JAL": [player(2, 20, "jugador-jal", "JAL", "pg_jalisco")],
        "ZAC": [player(3, 30, "jugador-zac", "ZAC", "pg_zacatecas")],
    }

    monkeypatch.setattr(
        regional,
        "_query_region",
        lambda region: data[region],
    )

    result = regional.fetch_all_regional_players()

    assert result["completa"] is True
    assert result["nodos_consultados"] == ["AGS", "JAL", "ZAC"]
    assert result["total"] == 3
    assert [item["region"] for item in result["jugadores"]] == [
        "AGS", "JAL", "ZAC"
    ]


def test_fetch_all_regional_players_rejects_duplicates(monkeypatch):
    duplicated = player(1, 10, "jugador-ags", "AGS", "pg_ags")

    monkeypatch.setattr(
        regional,
        "_query_region",
        lambda region: [duplicated, duplicated] if region == "AGS" else [],
    )

    with pytest.raises(regional.RegionalDataIntegrityError, match="duplicado"):
        regional.fetch_all_regional_players()


def test_fetch_all_regional_players_rejects_wrong_region(monkeypatch):
    misplaced = player(1, 10, "jugador-jal", "JAL", "pg_jalisco")

    monkeypatch.setattr(
        regional,
        "_query_region",
        lambda region: [misplaced] if region == "AGS" else [],
    )

    with pytest.raises(regional.RegionalDataIntegrityError, match="asignado"):
        regional.fetch_all_regional_players()


def test_fetch_all_regional_players_reports_unavailable_node(monkeypatch):
    data = {
        "AGS": [player(1, 10, "jugador-ags", "AGS", "pg_ags")],
        "ZAC": [player(3, 30, "jugador-zac", "ZAC", "pg_zacatecas")],
    }

    def fake_query(region):
        if region == "JAL":
            raise psycopg.OperationalError("Nodo JAL no disponible")
        return data.get(region, [])

    monkeypatch.setattr(regional, "_query_region", fake_query)

    with pytest.raises(regional.RegionalQueryUnavailable) as error:
        regional.fetch_all_regional_players()

    assert error.value.regions == ["JAL"]
