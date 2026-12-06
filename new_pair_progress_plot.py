"""
Wykres historii rankingu ELO par bezpośrednio z data_new.xlsx.

Historię punktów buduje w pamięci przez
new_ranking_service.build_new_progress_export. Używane przez App.py (--plot)
i zakładkę Wykresy w GUI.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Iterable

import pandas as pd

from new_ranking_service import (
    NewTournamentProgressRow,
    build_new_progress_export,
    load_ranking_config,
    split_pair_name,
)


def normalize_text(value: str) -> str:
    """Normalizuje tekst do porównań odpornych na wielokrotne spacje."""
    return re.sub(r"\s+", " ", value.strip()).casefold()


def prepare_matplotlib_config_dir() -> None:
    """Ustawia zapisywalny katalog cache Matplotlib, jeśli użytkownik go nie wskazał."""
    if "MPLCONFIGDIR" in os.environ:
        return
    cache_dir = Path(tempfile.gettempdir()) / "turnieje_tp_matplotlib"
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(cache_dir)


def build_progress_rows(
    xlsx_path: Path,
    years: list[int],
    category: str | None,
    classes: list[str] | None,
    df: pd.DataFrame | None = None,
) -> list[NewTournamentProgressRow]:
    """Historia punktów w kolejności wyliczeń ELO; ``df`` pomija odczyt pliku."""
    result = build_new_progress_export(
        file_path=xlsx_path,
        years=years,
        category=category,
        classes=classes,
        df=df,
    )
    if not result.rows:
        raise ValueError("Brak wierszy historii dla wybranych filtrów.")
    return list(result.rows)


def unique_pairs(rows: Iterable[NewTournamentProgressRow]) -> list[dict]:
    """Zwraca unikalne pary (po pair_id) wraz z liczbą występów."""
    pairs: dict[str, dict] = {}
    for row in rows:
        pair_info = pairs.setdefault(row.pair_id, {
            "pair_id": row.pair_id,
            "para": row.pair_name,
            "wystepy": 0,
            "pierwszy": row.tournament_order,
            "ostatni": row.tournament_order,
        })
        pair_info["wystepy"] += 1
        pair_info["pierwszy"] = min(pair_info["pierwszy"], row.tournament_order)
        pair_info["ostatni"] = max(pair_info["ostatni"], row.tournament_order)

    return sorted(
        pairs.values(),
        key=lambda item: (
            item["para"].split(",")[-1].strip(),
            item["para"],
            item["pair_id"],
        ),
    )


def filter_pair_catalog(
    pairs: Iterable[dict],
    search_text: str | None,
) -> list[dict]:
    """Filtruje katalog par po fragmencie nazwy albo pair_id."""
    if not search_text:
        return list(pairs)
    normalized_search = normalize_text(search_text)
    return [
        pair
        for pair in pairs
        if normalized_search in normalize_text(pair["para"])
        or normalized_search in normalize_text(pair["pair_id"])
    ]


def print_pairs(pairs: Iterable[dict], limit: int) -> None:
    """Wypisuje dostępne pary w formacie przydatnym do argumentów CLI."""
    for index, pair in enumerate(pairs, start=1):
        if index > limit:
            print("... pominięto kolejne pozycje; zwiększ --limit, aby zobaczyć więcej.")
            break
        print(
            f"{index:>3}. [{pair['pair_id']}] {pair['para']} "
            f"| występy: {pair['wystepy']} "
            f"| turnieje: {pair['pierwszy']} - {pair['ostatni']}"
        )


def pair_rows_by_name(
    rows: Iterable[NewTournamentProgressRow],
    pair_name: str,
) -> list[NewTournamentProgressRow]:
    """Wyszukuje parę po pełnej nazwie; przy braku wyniku dopuszcza fragment."""
    normalized_pair = normalize_text(pair_name)
    exact_matches = [
        row for row in rows if normalize_text(row.pair_name) == normalized_pair
    ]
    if exact_matches:
        return exact_matches

    partial_matches = [
        row for row in rows if normalized_pair in normalize_text(row.pair_name)
    ]
    matched_pairs = sorted({row.pair_name for row in partial_matches})
    if len(matched_pairs) > 1:
        candidates = "\n".join(f"- {pair}" for pair in matched_pairs[:20])
        raise ValueError(
            "Podany fragment pasuje do wielu par. Doprecyzuj --pair.\n" + candidates
        )
    return partial_matches


def pair_rows_by_id(
    rows: Iterable[NewTournamentProgressRow],
    pair_id: str,
) -> list[NewTournamentProgressRow]:
    """Wyszukuje parę po pair_id z arkusza."""
    normalized_pair_id = pair_id.strip()
    return [row for row in rows if row.pair_id == normalized_pair_id]


def pair_rows_by_dancers(
    rows: Iterable[NewTournamentProgressRow],
    dancer_1: str,
    dancer_2: str,
) -> list[NewTournamentProgressRow]:
    """Wyszukuje parę po dwóch tancerzach, niezależnie od kolejności."""
    requested = {normalize_text(dancer_1), normalize_text(dancer_2)}
    return [
        row
        for row in rows
        if {normalize_text(name) for name in split_pair_name(row.pair_name)}
        == requested
    ]


def add_pair_selection(
    selections: list[tuple[str, list[NewTournamentProgressRow]]],
    selected_keys: set[str],
    pair_rows: list[NewTournamentProgressRow],
    selector_label: str,
) -> None:
    """Dodaje parę do listy serii, walidując brak wyników i duplikaty."""
    if not pair_rows:
        raise ValueError(f"Nie znaleziono występów pary: {selector_label}")

    # Ta sama nazwa bywa pod kilkoma pair_id: nie sklejamy ich w jedną serię.
    pair_ids = sorted({row.pair_id for row in pair_rows})
    if len(pair_ids) > 1:
        raise ValueError(
            f"{selector_label!r} pasuje do kilku par (pair_id: "
            f"{', '.join(pair_ids)}). Użyj --pair-id."
        )

    # Wiersze są już w kolejności wyliczeń ELO.
    pair_key = pair_rows[0].pair_id
    if pair_key in selected_keys:
        return

    selected_keys.add(pair_key)
    selections.append((pair_rows[0].pair_name, pair_rows))


def resolve_pair_series(
    rows: list[NewTournamentProgressRow],
    pair_names: Iterable[str],
    pair_ids: Iterable[str],
    dancer_1: str | None,
    dancer_2: str | None,
) -> list[tuple[str, list[NewTournamentProgressRow]]]:
    """Zamienia wybór z CLI na serie danych gotowe do wykresu."""
    selections: list[tuple[str, list[NewTournamentProgressRow]]] = []
    selected_keys: set[str] = set()

    for pair_id in pair_ids:
        add_pair_selection(
            selections,
            selected_keys,
            pair_rows_by_id(rows, pair_id),
            pair_id,
        )

    for pair_name in pair_names:
        add_pair_selection(
            selections,
            selected_keys,
            pair_rows_by_name(rows, pair_name),
            pair_name,
        )

    if dancer_1 and dancer_2:
        add_pair_selection(
            selections,
            selected_keys,
            pair_rows_by_dancers(rows, dancer_1, dancer_2),
            f"{dancer_1}, {dancer_2}",
        )
    elif dancer_1 or dancer_2:
        raise ValueError("Argumenty --tancerz1 i --tancerz2 muszą być podane razem.")

    return selections


def build_tournament_axis(
    pair_series: list[tuple[str, list[NewTournamentProgressRow]]],
) -> tuple[dict[int, int], list[str]]:
    """Wspólna oś X: turnieje (tournament_order) z występów wybranych par."""
    tournaments: dict[int, NewTournamentProgressRow] = {}
    for _, rows in pair_series:
        for row in rows:
            tournaments.setdefault(row.tournament_order, row)

    ordered = sorted(tournaments)
    x_by_order = {order: index for index, order in enumerate(ordered, start=1)}
    labels = [
        f"{tournaments[order].year}\n{tournaments[order].tournament_name} "
        f"({tournaments[order].exact_category})"
        for order in ordered
    ]
    return x_by_order, labels


def class_thresholds(config_path: Path) -> list[tuple[str, float]]:
    """Progi defaultelo<KLASA> z config.txt (bez OPEN), rosnąco."""
    elos = load_ranking_config(config_path).class_default_elos
    return sorted(
        ((klasa, value) for klasa, value in elos.items() if klasa and klasa != "OPEN"),
        key=lambda item: (item[1], item[0]),
    )


def draw_pair_progress(
    fig,
    pair_series: list[tuple[str, list[NewTournamentProgressRow]]],
    source_path: Path,
    config_path: Path,
    title: str | None = None,
) -> None:
    """Rysuje wykres ELO jednej albo wielu par na podanej figurze matplotlib."""
    if not pair_series:
        raise ValueError("Nie wybrano żadnej pary do wykresu.")

    from matplotlib import colormaps

    x_by_key, labels = build_tournament_axis(pair_series)
    fig.set_size_inches(min(max(10.0, len(labels) * 1.05), 28.0), 6.5)
    ax = fig.add_subplot()
    ax.grid(True, color="#e5e7eb")
    ax.set_axisbelow(True)

    all_y: list[float] = []
    for _, ordered_rows in pair_series:
        all_y.extend(row.points_after for row in ordered_rows)

    if all_y:
        thresholds = class_thresholds(config_path)
        visible_values = all_y + [value for _, value in thresholds]
        min_value = min(visible_values)
        max_value = max(visible_values)
        margin = max(35.0, (max_value - min_value) * 0.06)
        ax.set_ylim(min_value - margin, max_value + margin)

        for class_name, value in thresholds:
            ax.axhline(
                y=value,
                color="#9aa4ad",
                linestyle="--",
                linewidth=1.1,
                alpha=0.75,
                zorder=1,
            )
            ax.text(
                x=0.01,
                y=value,
                s=f"Klasa {class_name}: {value:.0f}",
                color="#4b5563",
                fontsize=8.5,
                fontweight="semibold",
                va="bottom",
                ha="left",
                transform=ax.get_yaxis_transform(),
                zorder=2,
            )

    cmap = colormaps["tab10" if len(pair_series) <= 10 else "tab20"]
    palette = [cmap(index % cmap.N) for index in range(len(pair_series))]

    for series_index, (pair_name, ordered_rows) in enumerate(pair_series):
        x_values = [x_by_key[row.tournament_order] for row in ordered_rows]
        y_values = [row.points_after for row in ordered_rows]

        ax.plot(
            x_values,
            y_values,
            marker="o",
            linewidth=2.4,
            markersize=7,
            label=pair_name,
            color=palette[series_index],
        )

        if len(pair_series) == 1:
            for x_value, y_value, row in zip(x_values, y_values, ordered_rows):
                ax.annotate(
                    f"{y_value:.0f}",
                    (x_value, y_value),
                    textcoords="offset points",
                    xytext=(0, 8),
                    ha="center",
                    fontsize=8,
                )
                ax.annotate(
                    f"#{row.place}",
                    (x_value, y_value),
                    textcoords="offset points",
                    xytext=(0, -14),
                    ha="center",
                    fontsize=8,
                    color="dimgray",
                )
        else:
            ax.annotate(
                f"{y_values[-1]:.0f}",
                (x_values[-1], y_values[-1]),
                textcoords="offset points",
                xytext=(7, 0),
                ha="left",
                va="center",
                fontsize=8,
                color=palette[series_index],
            )

    if title:
        chart_title = title
    elif len(pair_series) == 1:
        chart_title = f"Historia rankingu ELO: {pair_series[0][0]}"
    else:
        chart_title = "Historia rankingu ELO wybranych par"

    ax.set_title(chart_title, pad=18)
    ax.set_xlabel("Turnieje chronologicznie")
    ax.set_ylabel("Ranking ELO")
    ax.set_xticks(list(range(1, len(labels) + 1)))
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.margins(x=0.03)

    if len(pair_series) > 1:
        ax.legend(title="Pary", loc="upper left", bbox_to_anchor=(1.01, 1))

    fig.text(
        0.01,
        0.01,
        f"Źródło: {source_path.name} | punkty po występie",
        fontsize=8,
        color="dimgray",
    )
    right_margin = 0.78 if len(pair_series) > 1 else 1
    fig.tight_layout(rect=(0, 0.03, right_margin, 1))


def plot_pair_progress(
    pair_series: list[tuple[str, list[NewTournamentProgressRow]]],
    source_path: Path,
    config_path: Path,
    output_path: Path | None,
    show_plot: bool,
    title: str | None,
) -> None:
    """Rysuje wykres ELO w CLI: zapisuje do PNG i/lub pokazuje okno."""
    prepare_matplotlib_config_dir()
    try:
        from matplotlib.figure import Figure
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "Brak paczki `matplotlib`. Zainstaluj: python3 -m pip install matplotlib"
        ) from exc

    if show_plot:
        import matplotlib.pyplot as plt
        fig = plt.figure()
    else:
        fig = Figure()

    draw_pair_progress(fig, pair_series, source_path, config_path, title)

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_path, dpi=160, bbox_inches="tight")
        print(f"Zapisano wykres: {output_path}")

    if show_plot:
        plt.show()
