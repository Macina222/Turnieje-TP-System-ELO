#!/usr/bin/env python3
"""
Komendy CLI wywoływane z App.py:
- run_export_progress: eksport historii zmian punktów do CSV,
- run_plot: wykresy ELO par (i --list-pairs).

Błędy danych wejściowych zgłaszane są jako ValueError / FileNotFoundError;
komunikat wypisuje App.py.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from new_ranking_service import (
    _normalize_base_category,
    build_new_progress_export,
    list_available_categories_for_years_xlsx,
    list_available_classes_for_category_and_years_xlsx,
    list_available_years_xlsx,
    load_xlsx_data,
    parse_class_arguments,
    parse_year_arguments,
    save_new_progress_csv,
)


def _load_inputs(
    args: argparse.Namespace,
    project_dir: Path,
) -> tuple[Path, pd.DataFrame, list[int], str, list[str] | None]:
    """Wczytuje xlsx i sprawdza --years, --category, --classes."""
    xlsx_path = Path(args.input_excel) if args.input_excel else project_dir / "data_new.xlsx"
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku: {xlsx_path}")
    df = load_xlsx_data(xlsx_path)

    years = parse_year_arguments(args.years, list_available_years_xlsx(df))
    if not years:
        raise ValueError("Brak lat do przetworzenia.")

    if not args.category:
        raise ValueError("Wymagana kategoria (--category).")
    category = _normalize_base_category(args.category)
    available_categories = list_available_categories_for_years_xlsx(df, years)
    if category not in available_categories:
        raise ValueError(
            f"Kategoria {category} niedostępna. Dostępne: {', '.join(available_categories)}"
        )

    classes = parse_class_arguments(
        args.classes,
        list_available_classes_for_category_and_years_xlsx(df, category, years),
    )
    return xlsx_path, df, years, category, classes


def run_export_progress(args: argparse.Namespace, project_dir: Path) -> int:
    """Eksportuje historię zmian punktów do CSV. Zwraca kod wyjścia."""
    _, df, years, category, classes = _load_inputs(args, project_dir)

    output_path = (
        Path(args.export_output) if args.export_output
        else project_dir / "csv" / f"progress_{category}_{'_'.join(map(str, years))}.csv"
    )
    result = build_new_progress_export(
        years=years, category=category, classes=classes, df=df,
    )
    saved_path = save_new_progress_csv(result, output_path, delimiter=args.delimiter)
    classes_label = ", ".join(result.included_classes) or "wszystkie"
    print(f"Zapisano CSV: {saved_path}")
    print(
        f"Wiersze: {len(result.rows)} | turnieje: {result.tournaments_processed} | "
        f"kategoria: {result.category} | klasy: {classes_label}"
    )
    return 0


def run_plot(args: argparse.Namespace, project_dir: Path) -> int:
    """Rysuje wykres ELO par albo wypisuje pary (--list-pairs). Zwraca kod wyjścia."""
    from new_pair_progress_plot import (
        build_progress_rows,
        filter_pair_catalog,
        plot_pair_progress,
        print_pairs,
        resolve_pair_series,
        unique_pairs,
    )

    if bool(args.tancerz1) != bool(args.tancerz2):
        raise ValueError("--tancerz1 i --tancerz2 muszą być użyte razem.")

    xlsx_path, df, years, category, classes = _load_inputs(args, project_dir)
    rows = build_progress_rows(xlsx_path, years, category, classes, df=df)

    if args.list_pairs:
        print(f"Plik: {xlsx_path}")
        print_pairs(filter_pair_catalog(unique_pairs(rows), args.search), max(args.limit or 50, 1))
        return 0

    pair_series = resolve_pair_series(
        rows=rows,
        pair_names=args.pair or [],
        pair_ids=args.pair_id or [],
        dancer_1=args.tancerz1,
        dancer_2=args.tancerz2,
    )
    if not pair_series:
        raise ValueError("Nie wybrano par do wykresu (--pair, --pair-id albo --tancerz1/2).")

    output_path = None
    if args.plot_output:
        output_path = Path(args.plot_output)
        if not output_path.is_absolute() and len(output_path.parts) == 1:
            output_path = project_dir / "img" / output_path

    plot_pair_progress(
        pair_series=pair_series,
        source_path=xlsx_path,
        config_path=project_dir / "config.txt",
        output_path=output_path,
        # Bez --plot-output zawsze pokazujemy okno; z nim tylko przy --show.
        show_plot=args.show or not args.plot_output,
        title=args.title,
    )
    return 0
