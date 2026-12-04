import base64

from matplotlib.figure import Figure

from uniselecciones_api.core.institution_analytics import (
    _plot_match_results,
    build_institution_analytics,
)


def test_results_chart_only_shows_wins_and_losses():
    axes = Figure().subplots()

    _plot_match_results(
        axes,
        {1000000: "Gallos Uaa"},
        {1000000: {"ganados": 3, "perdidos": 1}},
    )

    assert [text.get_text() for text in axes.get_legend().get_texts()] == [
        "Ganados",
        "Perdidos",
    ]
    assert list(axes.containers[0].datavalues) == [3]
    assert list(axes.containers[1].datavalues) == [1]
    winner_x = axes.containers[0].patches[0].get_x()
    loser_x = axes.containers[1].patches[0].get_x()
    assert winner_x < loser_x


def test_build_analytics_renders_all_three_charts_as_png():
    payload = build_institution_analytics(
        selections=[
            {"id_seleccion": 1, "nombre": "Gallos Uaa Femenil"},
            {"id_seleccion": 2, "nombre": "Gallos Uaa"},
        ],
        statistics=[
            {
                "id_seleccion": 1,
                "id_jugador": 10,
                "jugador": "Jugadora prueba",
                "metrica": "puntos",
                "total": 20,
            },
            {
                "id_seleccion": 1,
                "id_jugador": 10,
                "jugador": "Jugadora prueba",
                "metrica": "rebotes",
                "total": 5,
            },
            {
                "id_seleccion": 1,
                "id_jugador": 10,
                "jugador": "Jugadora prueba",
                "metrica": "asistencias",
                "total": 4,
            },
        ],
        match_results=[
            {"id_seleccion": 1, "ganados": 1, "perdidos": 1},
            {"id_seleccion": 2, "ganados": 3, "perdidos": 1},
        ],
    )

    charts = payload["graficas"]
    assert [chart["id"] for chart in charts] == [
        "puntos-jugador",
        "estadisticas-seleccion",
        "resultados-seleccion",
    ]
    for chart in charts:
        image = base64.b64decode(chart["imagen_base64"])
        assert image.startswith(b"\x89PNG\r\n\x1a\n")
