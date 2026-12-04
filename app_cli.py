#!/usr/bin/env python3
"""
CLI handlers for App.py extended commands.

This module provides the CLI command implementations that App.py delegates to:
- run_export_progress: Export progress history to CSV
- run_plot: Generate ELO charts for pairs
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root to path
_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def run_export_progress(args: argparse.Namespace, project_dir: Path) -> int:
    """
    Export progress history to CSV.

    Args:
        args: Parsed command-line arguments
        project_dir: Project root directory

    Returns:
        Exit code (0 = success, 1 = error)
    """
    try:
        from new_progress_export import (
            build_new_progress_export,
            save_new_progress_csv,
        )
        from new_ranking_service import (
            list_available_categories_for_years_xlsx,
            list_available_classes_for_category_and_years_xlsx,
            list_available_years_xlsx,
            load_xlsx_data,
        )
    except ImportError as exc:
        print(f"Błąd: Wymagany moduł niedostępny: {exc}", file=sys.stderr)
        return 1

    # Parse years
    try:
        from new_ranking_service import parse_year_arguments
        xlsx_path = Path(args.input_excel) if args.input_excel else project_dir / "data_new.xlsx"
        df = load_xlsx_data(xlsx_path)
        available_years = list_available_years_xlsx(df)
    except Exception as exc:  # noqa: BLE001
        print(f"Błąd odczytu lat: {exc}", file=sys.stderr)
        return 1

    selected_years = parse_year_arguments(args.years, available_years) if args.years else list(available_years)

    if not selected_years:
        print("Błąd: Brak lat do przetworzenia.", file=sys.stderr)
        return 1

    if not args.category:
        print("Błąd: Wymagana kategoria (--category).", file=sys.stderr)
        return 1

    category = args.category.strip().upper()
    classes = args.classes if args.classes else None
    output_path = Path(args.export_output) if args.export_output else None
    delimiter = args.delimiter

    # Determine default output path
    if not output_path:
        csv_dir = project_dir / "csv"
        csv_dir.mkdir(parents=True, exist_ok=True)
        output_path = csv_dir / f"progress_{category}_{'_'.join(map(str, selected_years))}.csv"

    try:
        xlsx_path = Path(args.input_excel) if args.input_excel else project_dir / "data_new.xlsx"
        if not xlsx_path.is_file():
            print(f"Błąd: Nie znaleziono pliku: {xlsx_path}", file=sys.stderr)
            return 1

        # Validate category
        available_categories = list_available_categories_for_years_xlsx(df, selected_years)
        if category not in available_categories:
            print(f"Błąd: Kategoria {category} niedostępna. Dostępne: {available_categories}", file=sys.stderr)
            return 1

        # Validate classes
        if classes:
            available_classes = list_available_classes_for_category_and_years_xlsx(df, category, selected_years)
            invalid = [c for c in classes if c.upper() not in [ac.upper() for ac in available_classes]]
            if invalid:
                print(f"Błąd: Nieznane klasy: {invalid}. Dostępne: {available_classes}", file=sys.stderr)
                return 1

        result = build_new_progress_export(
            file_path=xlsx_path,
            category=category,
            years=selected_years,
            classes=classes,
        )
        saved_path = save_new_progress_csv(result, output_path, delimiter=delimiter)
        print(f"Zapisano CSV: {saved_path}")
        print(
            f"Wiersze: {len(result.rows)} | turnieje: {result.tournaments_processed} | "
            f"kategoria: {result.category} | klasy: {', '.join(result.included_classes) if result.included_classes else 'wszystkie'}"
        )

    except Exception as exc:  # noqa: BLE001
        print(f"Błąd eksportu: {exc}", file=sys.stderr)
        return 1


def run_plot(args: argparse.Namespace, project_dir: Path) -> int:
    """
    Generate ELO progress charts for pairs.

    Args:
        args: Parsed command-line arguments
        project_dir: Project root directory

    Returns:
        Exit code (0 = success, 1 = error)
    """
    try:
        from new_pair_progress_plot import (
            build_progress_rows,
            filter_pair_catalog,
            normalize_text,
            plot_pair_progress,
            resolve_pair_series,
            unique_pairs,
        )
        from new_ranking_service import (
            list_available_categories_for_years_xlsx,
            list_available_classes_for_category_and_years_xlsx,
            list_available_years_xlsx,
            load_xlsx_data,
        )

    except ImportError as exc:
        print(f"Błąd: Wymagany moduł niedostępny: {exc}", file=sys.stderr)
        return 1

    # Parse years
    try:
        xlsx_path = Path(args.input_excel) if args.input_excel else project_dir / "data_new.xlsx"
        df = load_xlsx_data(xlsx_path)
        available_years = list_available_years_xlsx(df)
    except Exception as exc:  # noqa: BLE001
        print(f"Błąd odczytu lat: {exc}", file=sys.stderr)
        return 1

    selected_years = available_years
    if args.years:
        from new_ranking_service import parse_year_arguments
        selected_years = parse_year_arguments(args.years, available_years)

    if not selected_years:
        print("Błąd: Brak lat do przetworzenia.", file=sys.stderr)
        return 1

    if not args.category and not args.list_pairs:
        print("Błąd: Wymagana kategoria (--category).", file=sys.stderr)
        return 1

    category = args.category.strip().upper() if args.category else None
    classes = args.classes if args.classes else None

    # Collect pair selection
    requested_pairs = list(args.pair) if args.pair else []
    requested_pair_ids = list(args.pair_id) if args.pair_id else []
    dancer_1 = args.tancerz1
    dancer_2 = args.tancerz2

    if (dancer_1 and not dancer_2) or (dancer_2 and not dancer_1):
        print("Błąd: --tancerz1 i --tancerz2 muszą być użyte razem.", file=sys.stderr)
        return 1

    try:
        xlsx_path = Path(args.input_excel) if args.input_excel else project_dir / "data_new.xlsx"
        if not xlsx_path.is_file():
            print(f"Błąd: Nie znaleziono pliku: {xlsx_path}", file=sys.stderr)
            return 1

        if not category:
            print("Błąd: Wymagana kategoria (--category).", file=sys.stderr)
            return 1

        # Validate category
        available_categories = list_available_categories_for_years_xlsx(df, selected_years)
        if category not in available_categories:
            print(f"Błąd: Kategoria {category} niedostępna. Dostępne: {available_categories}", file=sys.stderr)
            return 1

        # Validate classes
        if classes:
            available_classes = list_available_classes_for_category_and_years_xlsx(df, category, selected_years)
            invalid = [c for c in classes if c.upper() not in [ac.upper() for ac in available_classes]]
            if invalid:
                print(f"Błąd: Nieznane klasy: {invalid}. Dostępne: {available_classes}", file=sys.stderr)
                return 1

        rows = build_progress_rows(
            xlsx_path,
            selected_years,
            category,
            classes,
        )

    except Exception as exc:  # noqa: BLE001
        print(f"Błąd budowania danych: {exc}", file=sys.stderr)
        return 1

    # List pairs mode
    if args.list_pairs:
        pairs = filter_pair_catalog(unique_pairs(rows), args.search)
        print(f"Plik: {xlsx_path}")
        limit = max(args.limit, 1) if args.limit else 50
        for index, pair in enumerate(pairs, start=1):
            if index > limit:
                print(f"... pominięto kolejne pozycje; zwiększ --limit, aby zobaczyć więcej.")
                break
            print(
                f"{index:>3}. [{pair['pair_id']}] {pair['para']} "
                f"| występy: {pair['wystepy']} "
                f"| turnieje: {pair['pierwszy']} - {pair['ostatni']}"
            )
        return 0

    # Resolve pair selection
    try:
        pair_series = resolve_pair_series(
            rows=rows,
            pair_names=requested_pairs,
            pair_ids=requested_pair_ids,
            dancer_1=dancer_1,
            dancer_2=dancer_2,
        )
    except ValueError as exc:
        print(f"Błąd wyboru par: {exc}", file=sys.stderr)
        return 1

    if not pair_series:
        print("Błąd: Nie wybrano par do wykresu.", file=sys.stderr)
        return 1

    # Resolve output mode
    output_path = None
    show_plot = args.show
    if args.plot_output:
        output_path = Path(args.plot_output)
        if not output_path.is_absolute() and len(output_path.parts) == 1:
            img_dir = project_dir / "img"
            img_dir.mkdir(parents=True, exist_ok=True)
            output_path = img_dir / output_path
        # If --plot-output is given without --show, default to not showing
        if not args.show:
            show_plot = False

    # If neither output nor show specified, prompt (but in CLI non-interactive, default to show)
    if not args.plot_output and not args.show:
        show_plot = True

    try:
        plot_pair_progress(
            pair_series=pair_series,
            source_path=xlsx_path,
            config_path=project_dir / "config.txt",
            output_path=output_path,
            show_plot=show_plot,
            title=args.title,
        )
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"Błąd rysowania wykresu: {exc}", file=sys.stderr)
        return 1