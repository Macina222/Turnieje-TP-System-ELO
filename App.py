"""
Punkt wejścia aplikacji rankingu ELO — centralne centrum sterowania.

Ten moduł spina warstwę użytkownika z backendem obliczeniowym i udostępnia
wszystkie funkcje aplikacji z jednego miejsca:
1. Ranking ELO
2. Eksport historii zmian punktów (CSV)
3. Rysowanie wykresów historii ELO par

Uruchamiaj z GUI (domyślnie) lub CLI (--cli / argumenty obliczeń).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from new_ranking_service import (
    run_cli_from_args,
    run_cli_interactive,
)

try:
    import tkinter as tk
except ModuleNotFoundError:
    tk = None


def build_argument_parser() -> argparse.ArgumentParser:
    """Buduje parser argumentów współdzielony przez GUI i tryb terminalowy."""

    parser = argparse.ArgumentParser(
        description="Kalkulator rankingu ELO dla data_new.xlsx."
    )
    parser.add_argument(
        "--input-excel",
        help="Ścieżka pliku xlsx. Domyślnie: data_new.xlsx.",
    )
    # Ranking filters
    parser.add_argument(
        "--category",
        help="Kategoria bazowa rankingu, np. V albo III.",
    )
    parser.add_argument(
        "--years",
        nargs="+",
        help="Lata lub zakresy lat, np. 2024 2025 albo 2021-2025.",
    )
    parser.add_argument(
        "--classes",
        nargs="+",
        help="Klasy do uwzględnienia, np. B A albo S. Brak = wszystkie.",
    )
    parser.add_argument(
        "--output",
        help="Opcjonalna ścieżka pliku wyjściowego dla jednej kategorii (ranking).",
    )
    parser.add_argument(
        "--output-dir",
        default="txt",
        help="Katalog wyjściowy dla --all-categories. Domyślnie: txt.",
    )
    parser.add_argument(
        "--all-categories",
        action="store_true",
        help="Wygeneruj raporty dla wszystkich kategorii dostępnych w latach.",
    )
    # Export progress CSV
    parser.add_argument(
        "--export-progress",
        action="store_true",
        help="Eksportuj historię zmian punktów do CSV (wymaga --category, --years).",
    )
    parser.add_argument(
        "--export-output",
        help="Ścieżka pliku CSV dla --export-progress.",
    )
    parser.add_argument(
        "--delimiter",
        default=";",
        help="Separator CSV (domyślnie średnik).",
    )
    # Plot
    parser.add_argument(
        "--plot",
        action="store_true",
        help="Rysuj wykres ELO par (wymaga --category, --years).",
    )
    parser.add_argument(
        "--pair",
        action="append",
        help="Nazwa pary do wykresu (można wielokrotnie).",
    )
    parser.add_argument(
        "--pair-id",
        action="append",
        help="ID pary do wykresu (można wielokrotnie).",
    )
    parser.add_argument(
        "--tancerz1",
        help="Pierwszy tancerz pary (używaj z --tancerz2).",
    )
    parser.add_argument(
        "--tancerz2",
        help="Drugi tancerz pary (używaj z --tancerz1).",
    )
    parser.add_argument(
        "--list-pairs",
        action="store_true",
        help="Wypisz dostępne pary zamiast rysować wykres.",
    )
    parser.add_argument(
        "--search",
        help="Filtr tekstowy dla --list-pairs.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Limit pozycji w --list-pairs (domyślnie 50).",
    )
    parser.add_argument(
        "--plot-output",
        help="Ścieżka zapisu wykresu PNG (dla --plot).",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Pokaż okno wykresu także przy --plot-output.",
    )
    parser.add_argument(
        "--title",
        help="Własny tytuł wykresu (dla --plot).",
    )
    # Mode
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Wymuś tryb terminalowy nawet jeśli tkinter jest dostępny.",
    )
    return parser


def main() -> None:
    """
    Wybiera tryb uruchomienia aplikacji.

    Kolejność decyzji jest następująca:
    1. jeśli podano argumenty obliczeń, uruchom tryb CLI z argumentów,
    2. jeśli wymuszono `--cli`, uruchom tryb interaktywny w terminalu,
    3. jeśli `tkinter` nie jest dostępny, przejdź do CLI,
    4. w przeciwnym razie uruchom GUI.
    """

    try:
        _dispatch(build_argument_parser().parse_args(), Path(__file__).resolve().parent)
    except (ValueError, FileNotFoundError) as exc:
        # Błędy danych wejściowych: krótki komunikat zamiast tracebacku.
        print(f"Błąd: {exc}", file=sys.stderr)
        raise SystemExit(1) from None


def _dispatch(args: argparse.Namespace, project_dir: Path) -> None:
    """Uruchamia tryb wybrany argumentami (patrz ``main``)."""
    # --- CLI: export progress ---
    if args.export_progress:
        from app_cli import run_export_progress
        raise SystemExit(run_export_progress(args, project_dir))

    # --- CLI: plot ---
    if args.plot or args.list_pairs:
        from app_cli import run_plot
        raise SystemExit(run_plot(args, project_dir))

    # --- CLI: ranking (existing logic) ---
    has_cli_arguments = bool(
        args.input_excel
        or args.category
        or args.years
        or args.classes
        or args.output
        or args.all_categories
    )

    if has_cli_arguments:
        raise SystemExit(run_cli_from_args(args, project_dir))

    if args.cli or tk is None:
        if tk is None:
            print("Moduł tkinter nie jest dostępny. Uruchamiam tryb terminalowy.")
        raise SystemExit(run_cli_interactive(project_dir, project_dir / "data_new.xlsx"))

    from app_gui import RankingApp

    app = RankingApp()
    app.mainloop()


if __name__ == "__main__":
    main()
