"""Gráficas institucionales construidas únicamente con datos de PostgreSQL."""

import base64
import logging
from collections.abc import Callable, Mapping, Sequence
from io import BytesIO

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

logger = logging.getLogger(__name__)
_METRICS = ("puntos", "rebotes", "asistencias")


def build_institution_analytics(
    selections: Sequence[Mapping[str, object]],
    statistics: Sequence[Mapping[str, object]],
    match_results: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Resume estadísticas y resultados reales, sin crear ni alterar registros."""
    selection_names = {
        int(selection["id_seleccion"]): str(selection["nombre"])
        for selection in selections
    }
    player_points: dict[int, dict[str, object]] = {}
    totals_by_selection = {
        selection_id: {metric: 0.0 for metric in _METRICS}
        for selection_id in selection_names
    }

    for statistic in statistics:
        selection_id = int(statistic["id_seleccion"])
        metric = str(statistic["metrica"])
        value = float(statistic["total"])
        if metric not in _METRICS or selection_id not in selection_names:
            continue

        totals_by_selection[selection_id][metric] += value
        if metric == "puntos":
            player_id = int(statistic["id_jugador"])
            player_points[player_id] = {
                "nombre": str(statistic["jugador"]),
                "seleccion": selection_names[selection_id],
                "puntos": player_points.get(player_id, {}).get("puntos", 0.0) + value,
            }

    results = {
        int(result["id_seleccion"]): {
            "ganados": int(result["ganados"]),
            "perdidos": int(result["perdidos"]),
            "empatados": int(result["empatados"]),
        }
        for result in match_results
    }

    charts = [
        _chart_metadata(
            "puntos-jugador",
            "Puntos por jugador",
            _player_points_insight(player_points),
            lambda axes: _plot_player_points(axes, player_points),
        ),
        _chart_metadata(
            "estadisticas-seleccion",
            "Estadísticas acumuladas por selección",
            _selection_insight(selection_names, totals_by_selection),
            lambda axes: _plot_selection_totals(
                axes,
                selection_names,
                totals_by_selection,
            ),
        ),
        _chart_metadata(
            "resultados-seleccion",
            "Resultados por selección",
            _results_insight(selection_names, results),
            lambda axes: _plot_match_results(axes, selection_names, results),
        ),
    ]
    return {
        "fuente": "PostgreSQL · estadísticas de partidos finalizados y resultados.",
        "graficas": charts,
    }


def _chart_metadata(
    chart_id: str,
    title: str,
    insight: str,
    draw: Callable[[Axes], None],
) -> dict[str, str]:
    return {
        "id": chart_id,
        "titulo": title,
        "analisis": insight,
        "imagen_base64": _render_chart(draw),
    }


def _render_chart(draw: Callable[[Axes], None]) -> str:
    figure = Figure(figsize=(9.2, 5.2), facecolor="#f3f5fa", layout="constrained")
    axes = figure.subplots()
    axes.set_facecolor("#ffffff")
    output = BytesIO()
    try:
        draw(axes)
        FigureCanvasAgg(figure).print_png(output)
        return base64.b64encode(output.getvalue()).decode("ascii")
    except Exception:
        logger.exception("No se pudo generar una gráfica institucional.")
        raise
    finally:
        figure.clear()


def _style_axes(axes: Axes) -> None:
    axes.spines["top"].set_visible(False)
    axes.spines["right"].set_visible(False)
    axes.grid(axis="y", alpha=0.18, linestyle="--")
    axes.set_axisbelow(True)
    axes.tick_params(colors="#334155", labelsize=10)


def _show_no_data(axes: Axes, title: str, message: str) -> None:
    axes.set_title(title, loc="left", pad=12)
    axes.text(
        0.5,
        0.5,
        message,
        ha="center",
        va="center",
        transform=axes.transAxes,
        color="#64748b",
        wrap=True,
    )
    axes.set_xticks([])
    axes.set_yticks([])
    for spine in axes.spines.values():
        spine.set_visible(False)


def _plot_player_points(
    axes: Axes,
    player_points: Mapping[int, Mapping[str, object]],
) -> None:
    leaders = sorted(
        player_points.values(),
        key=lambda player: float(player["puntos"]),
    )[-10:]
    if not leaders:
        _show_no_data(
            axes,
            "Puntos por jugador · datos de PostgreSQL",
            "Aún no hay puntos registrados en partidos finalizados.",
        )
        return

    labels = [f"{player['nombre']} · {player['seleccion']}" for player in leaders]
    values = [float(player["puntos"]) for player in leaders]
    axes.barh(labels, values, color="#d9233d", height=0.68)
    axes.set_title(
        "Puntos acumulados · datos de PostgreSQL",
        loc="left",
        pad=12,
        fontsize=13,
    )
    axes.set_xlabel("Puntos")
    axes.grid(axis="x", alpha=0.18, linestyle="--")
    axes.grid(axis="y", visible=False)
    axes.invert_yaxis()
    axes.spines["top"].set_visible(False)
    axes.spines["right"].set_visible(False)
    axes.tick_params(colors="#334155", labelsize=10)


def _plot_selection_totals(
    axes: Axes,
    selection_names: Mapping[int, str],
    totals: Mapping[int, Mapping[str, float]],
) -> None:
    selection_ids = list(selection_names)
    if not selection_ids or not any(
        value > 0 for metrics in totals.values() for value in metrics.values()
    ):
        _show_no_data(
            axes,
            "Estadísticas por selección · datos de PostgreSQL",
            "Aún no hay puntos, rebotes o asistencias registrados.",
        )
        return

    positions = list(range(len(selection_ids)))
    width = 0.24
    colors = {"puntos": "#d9233d", "rebotes": "#246bfe", "asistencias": "#16a36a"}
    for metric_index, metric in enumerate(_METRICS):
        offset = (metric_index - 1) * width
        axes.bar(
            [position + offset for position in positions],
            [totals[selection_id][metric] for selection_id in selection_ids],
            width,
            label=metric.capitalize(),
            color=colors[metric],
        )
    axes.set_title("Totales registrados · datos de PostgreSQL", loc="left", fontsize=13)
    axes.set_ylabel("Valor acumulado")
    axes.set_xticks(
        positions,
        [selection_names[selection_id] for selection_id in selection_ids],
        rotation=18,
        ha="right",
    )
    axes.legend(frameon=False, ncols=3, fontsize=9)
    _style_axes(axes)


def _plot_match_results(
    axes: Axes,
    selection_names: Mapping[int, str],
    results: Mapping[int, Mapping[str, int]],
) -> None:
    selection_ids = list(selection_names)
    if not selection_ids or not any(
        sum(results.get(selection_id, {}).values()) > 0
        for selection_id in selection_ids
    ):
        _show_no_data(
            axes,
            "Resultados · datos de PostgreSQL",
            "Aún no hay partidos finalizados con marcador registrado.",
        )
        return

    positions = list(range(len(selection_ids)))
    wins = [
        results.get(selection_id, {}).get("ganados", 0)
        for selection_id in selection_ids
    ]
    draws = [
        results.get(selection_id, {}).get("empatados", 0)
        for selection_id in selection_ids
    ]
    losses = [
        results.get(selection_id, {}).get("perdidos", 0)
        for selection_id in selection_ids
    ]
    axes.bar(positions, wins, label="Ganados", color="#16a36a")
    axes.bar(positions, draws, bottom=wins, label="Empatados", color="#d8a125")
    loss_bottom = [win + draw for win, draw in zip(wins, draws, strict=True)]
    axes.bar(
        positions,
        losses,
        bottom=loss_bottom,
        label="Perdidos",
        color="#d9233d",
    )
    axes.set_title(
        "Partidos finalizados · datos de PostgreSQL", loc="left", fontsize=13
    )
    axes.set_ylabel("Partidos")
    axes.set_xticks(
        positions,
        [selection_names[selection_id] for selection_id in selection_ids],
        rotation=18,
        ha="right",
    )
    axes.legend(frameon=False, ncols=3, fontsize=9)
    _style_axes(axes)


def _player_points_insight(
    player_points: Mapping[int, Mapping[str, object]],
) -> str:
    if not player_points:
        return "Se actualizará cuando existan puntos de partidos finalizados."
    leader = max(player_points.values(), key=lambda player: float(player["puntos"]))
    return (
        f"Máximo anotador: {leader['nombre']} ({leader['seleccion']}), "
        f"con {float(leader['puntos']):g} puntos acumulados."
    )


def _selection_insight(
    selection_names: Mapping[int, str],
    totals: Mapping[int, Mapping[str, float]],
) -> str:
    if not selection_names or not any(
        metrics["puntos"] > 0 for metrics in totals.values()
    ):
        return "Se actualizará cuando haya estadísticas registradas."
    leader_id = max(selection_names, key=lambda key: totals[key]["puntos"])
    return (
        f"{selection_names[leader_id]} acumula más puntos: "
        f"{totals[leader_id]['puntos']:g}."
    )


def _results_insight(
    selection_names: Mapping[int, str],
    results: Mapping[int, Mapping[str, int]],
) -> str:
    if not selection_names or not any(
        sum(results.get(selection_id, {}).values()) > 0
        for selection_id in selection_names
    ):
        return "Se actualizará al finalizar partidos y registrar sus marcadores."
    leader_id = max(
        selection_names,
        key=lambda key: results.get(key, {}).get("ganados", 0),
    )
    wins = results.get(leader_id, {}).get("ganados", 0)
    return f"{selection_names[leader_id]} registra más victorias: {wins}."
