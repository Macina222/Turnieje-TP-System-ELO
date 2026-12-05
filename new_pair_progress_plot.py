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

from new_ranking_service import (
    build_new_progress_export,
    load_ranking_config,
    split_pair_name,
)


def normalize_text(value: str) -> str:
    """Normalizuje tekst do porównań odpornych na wielokrotne spacje."""
    return re.sub(r"\s+", " ", value.strip()).casefold()


def parse_number(value: str) -> float:
    """Parsuje liczbę z kropką albo przecinkiem dziesiętnym."""
    return float(value.strip().replace(",", "."))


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
) -> list[dict[str, str]]:
    """Buduje słownikowe wiersze historii punktów z arkusza xlsx."""
    result = build_new_progress_export(
        file_path=xlsx_path,
        years=years,
        category=category,
        classes=classes,
    )
    rows: list[dict[str, str]] = []
    for row_order, row in enumerate(result.rows, start=1):
        dancer_1, dancer_2 = split_pair_name(row.pair_name)
        rows.append({
            "rok": str(row.year),
            "kolejnosc_turnieju": str(row.tournament_order),
            "kod_turnieju": row.tournament_code,
            "turniej": row.tournament_name,
            "kategoria_bazowa": row.category,
            "podkategoria": row.exact_category,
            "klasa": row.klasa,
            "lokata": str(row.place),
            "pair_id": row.pair_id,
            "para": row.pair_name,
            "tancerz_1": dancer_1,
            "tancerz_2": dancer_2,
            "punkty_przed": f"{row.points_before:.2f}",
            "punkty_po": f"{row.points_after:.2f}",
            "roznica_punktow": f"{row.points_delta:.2f}",
            "_row_order": str(row_order),
        })

    if not rows:
        raise ValueError("Brak wierszy historii dla wybranych filtrów.")
    return rows


def unique_pairs(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    """Zwraca unikalne pary wraz z liczbą występów."""
    pairs: dict[str, dict[str, str]] = {}
    for row in rows:
        key = row["pair_id"] or normalize_text(row["para"])
        if key not in pairs:
            pairs[key] = {
                "pair_id": row["pair_id"],
                "para": row["para"],
                "wystepy": "0",
                "pierwszy": row["kolejnosc_turnieju"],
                "ostatni": row["kolejnosc_turnieju"],
            }
        pair_info = pairs[key]
        pair_info["wystepy"] = str(int(pair_info["wystepy"]) + 1)
        if int(row["kolejnosc_turnieju"]) < int(pair_info["pierwszy"]):
            pair_info["pierwszy"] = row["kolejnosc_turnieju"]
        if int(row["kolejnosc_turnieju"]) > int(pair_info["ostatni"]):
            pair_info["ostatni"] = row["kolejnosc_turnieju"]

    return sorted(
        pairs.values(),
        key=lambda item: (
            item["para"].split(",")[-1].strip(),
            item["para"],
            item["pair_id"],
        ),
    )


def filter_pair_catalog(
    pairs: Iterable[dict[str, str]],
    search_text: str | None,
) -> list[dict[str, str]]:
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


def print_pairs(pairs: Iterable[dict[str, str]], limit: int) -> None:
    """Wypisuje dostępne pary w formacie przydatnym do argumentów CLI."""
    for index, pair in enumerate(pairs, start=1):
        if index > limit:
            print(f"... pominięto kolejne pozycje; zwiększ --limit, aby zobaczyć więcej.")
            break
        print(
            f"{index:>3}. [{pair['pair_id']}] {pair['para']} "
            f"| występy: {pair['wystepy']} "
            f"| turnieje: {pair['pierwszy']} - {pair['ostatni']}"
        )


def pair_rows_by_name(
    rows: Iterable[dict[str, str]],
    pair_name: str,
) -> list[dict[str, str]]:
    """Wyszukuje parę po pełnej nazwie; przy braku wyniku dopuszcza fragment."""
    normalized_pair = normalize_text(pair_name)
    exact_matches = [
        row for row in rows if normalize_text(row["para"]) == normalized_pair
    ]
    if exact_matches:
        return exact_matches

    partial_matches = [
        row for row in rows if normalized_pair in normalize_text(row["para"])
    ]
    matched_pairs = sorted({row["para"] for row in partial_matches})
    if len(matched_pairs) > 1:
        candidates = "\n".join(f"- {pair}" for pair in matched_pairs[:20])
        raise ValueError(
            "Podany fragment pasuje do wielu par. Doprecyzuj --pair.\n" + candidates
        )
    return partial_matches


def pair_rows_by_id(
    rows: Iterable[dict[str, str]],
    pair_id: str,
) -> list[dict[str, str]]:
    """Wyszukuje parę po pair_id z arkusza."""
    normalized_pair_id = pair_id.strip()
    return [row for row in rows if row["pair_id"] == normalized_pair_id]


def pair_rows_by_dancers(
    rows: Iterable[dict[str, str]],
    dancer_1: str,
    dancer_2: str,
) -> list[dict[str, str]]:
    """Wyszukuje parę po dwóch tancerzach, niezależnie od kolejności."""
    requested = {normalize_text(dancer_1), normalize_text(dancer_2)}
    return [
        row
        for row in rows
        if {normalize_text(row["tancerz_1"]), normalize_text(row["tancerz_2"])}
        == requested
    ]


def sorted_pair_rows(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    """Sortuje występy zgodnie z kolejnością wyliczeń ELO."""
    return sorted(rows, key=lambda row: int(row.get("_row_order", "0") or 0))


def add_pair_selection(
    selections: list[tuple[str, list[dict[str, str]]]],
    selected_keys: set[str],
    pair_rows: list[dict[str, str]],
    selector_label: str,
) -> None:
    """Dodaje parę do listy serii, walidując brak wyników i duplikaty."""
    if not pair_rows:
        raise ValueError(f"Nie znaleziono występów pary: {selector_label}")

    ordered_rows = sorted_pair_rows(pair_rows)
    pair_name = ordered_rows[0]["para"]
    pair_key = ordered_rows[0]["pair_id"] or normalize_text(pair_name)
    if pair_key in selected_keys:
        return

    selected_keys.add(pair_key)
    selections.append((pair_name, ordered_rows))


def resolve_pair_series(
    rows: list[dict[str, str]],
    pair_names: Iterable[str],
    pair_ids: Iterable[str],
    dancer_1: str | None,
    dancer_2: str | None,
) -> list[tuple[str, list[dict[str, str]]]]:
    """Zamienia wybór z CLI na serie danych gotowe do wykresu."""
    selections: list[tuple[str, list[dict[str, str]]]] = []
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


def tournament_key(row: dict[str, str]) -> str:
    """Zwraca stabilny klucz turnieju/kategorii dla wspólnej osi X."""
    return "|".join([
        row["kolejnosc_turnieju"],
        row["rok"],
        row["kod_turnieju"],
        row["podkategoria"],
    ])


def format_tournament_label(row: dict[str, str]) -> str:
    """Buduje etykietę osi X dla pojedynczego występu."""
    return f"{row['rok']}\n{row['turniej']} ({row['podkategoria']})"


def build_tournament_axis(
    pair_series: list[tuple[str, list[dict[str, str]]]],
) -> tuple[dict[str, int], list[str]]:
    """Buduje wspólną oś X z sumy występów wybranych par."""
    tournaments: dict[str, dict[str, str]] = {}
    for _, rows in pair_series:
        for row in sorted_pair_rows(rows):
            key = tournament_key(row)
            if key not in tournaments:
                tournaments[key] = row

    ordered_keys = sorted(
        tournaments,
        key=lambda key: int(tournaments[key].get("_row_order", "0") or 0),
    )
    x_by_key = {key: index for index, key in enumerate(ordered_keys, start=1)}
    labels = [format_tournament_label(tournaments[key]) for key in ordered_keys]
    return x_by_key, labels


def class_thresholds(config_path: Path) -> list[tuple[str, float]]:
    """Progi defaultelo<KLASA> z config.txt (bez OPEN), rosnąco."""
    elos = load_ranking_config(config_path).class_default_elos
    return sorted(
        ((klasa, value) for klasa, value in elos.items() if klasa and klasa != "OPEN"),
        key=lambda item: (item[1], item[0]),
    )


def draw_pair_progress(
    fig,
    pair_series: list[tuple[str, list[dict[str, str]]]],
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
        all_y.extend([parse_number(row["punkty_po"]) for row in ordered_rows])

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
        x_values = [x_by_key[tournament_key(row)] for row in ordered_rows]
        y_values = [parse_number(row["punkty_po"]) for row in ordered_rows]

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
                    f"#{row['lokata']}",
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
    pair_series: list[tuple[str, list[dict[str, str]]]],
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
