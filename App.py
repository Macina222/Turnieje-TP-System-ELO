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
from pathlib import Path

from new_ranking_service import (
    build_default_new_output_filename,
    build_new_ranking,
    format_class_for_display,
    format_new_ranking_report,
    list_available_categories_for_years_xlsx,
    list_available_classes_for_category_and_years_xlsx,
    list_available_years_xlsx,
    load_xlsx_data,
    parse_classes_text,
    run_cli_from_args as run_new_cli_from_args,
    save_new_ranking_report,
)

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ModuleNotFoundError:
    tk = None
    filedialog = None
    messagebox = None
    ttk = None


def parse_years_text(value: str, available_years: list[int]) -> list[int]:
    """
    Zamienia tekst wpisany przez użytkownika na listę poprawnych lat.

    Obsługuje pojedyncze lata, listy rozdzielone przecinkami oraz zakresy typu
    `2021-2025`. Dodatkowo akceptuje skróty oznaczające wybór wszystkich lat.
    """

    text = value.strip()
    if not text:
        raise ValueError("Nie podano lat.")

    lowered = text.lower()
    if lowered in {"all", "wszystkie", "*"}:
        return list(available_years)

    available_set = set(available_years)
    selected: set[int] = set()

    for chunk in text.replace(";", ",").split(","):
        part = chunk.strip()
        if not part:
            continue

        if "-" in part:
            start_text, end_text = part.split("-", 1)
            start = int(start_text.strip())
            end = int(end_text.strip())
            if start > end:
                start, end = end, start
            for year in range(start, end + 1):
                selected.add(year)
            continue

        selected.add(int(part))

    invalid = sorted(year for year in selected if year not in available_set)
    if invalid:
        raise ValueError(
            "Niedostępne lata: " + ", ".join(str(year) for year in invalid)
        )

    return sorted(selected)


def parse_year_arguments(values: list[str] | None, available_years: list[int]) -> list[int]:
    """Parsuje lata przekazane przez argument `--years`."""

    if not values:
        return list(available_years)
    return parse_years_text(",".join(values), available_years)


def prompt_until_valid(prompt: str, parser) -> object:
    """Powtarza pytanie w CLI, dopóki parser nie zaakceptuje wartości."""

    while True:
        raw_value = input(prompt).strip()
        try:
            return parser(raw_value)
        except ValueError as exc:
            print(f"Błąd: {exc}")


def prompt_for_years(available_years: list[int]) -> list[int]:
    """Wyświetla użytkownikowi listę lat i zwraca poprawny wybór CLI."""

    print("Dostępne lata:")
    print(", ".join(str(year) for year in available_years))
    print("Wpisz np. 2024,2025 albo 2021-2025 albo all")
    return prompt_until_valid(
        "Lata do uwzględnienia: ",
        lambda value: parse_years_text(value, available_years),
    )


def prompt_for_category(categories: list[str]) -> str:
    """Pozwala wybrać kategorię przez numer pozycji albo symbol kategorii."""

    print("Dostępne kategorie:")
    categories = [c for c in categories if c]
    for index, category in enumerate(categories, start=1):
        print(f"{index}. {category}")

    def parse_category(value: str) -> str:
        """Waliduje pojedynczą odpowiedź użytkownika dotyczącą kategorii."""

        text = value.strip().upper()
        if not text:
            raise ValueError("Nie podano kategorii.")
        if text.isdigit():
            index = int(text)
            if 1 <= index <= len(categories):
                return categories[index - 1]
            raise ValueError("Numer kategorii jest poza zakresem.")
        if text in categories:
            return text
        raise ValueError("Nieznana kategoria.")

    return prompt_until_valid("Kategoria (numer lub symbol): ", parse_category)


def prompt_for_classes(available_classes: list[str]) -> list[str] | None:
    """Pozwala opcjonalnie zawęzić ranking do wybranych klas."""

    if not available_classes:
        return None

    print("Dostępne klasy:")
    for index, klasa in enumerate(available_classes, start=1):
        print(f"{index}. {format_class_for_display(klasa)}")
    print("Wpisz np. B,A albo 1,2 albo all")
    return prompt_until_valid(
        "Klasy do uwzględnienia (Enter lub all = wszystkie): ",
        lambda value: parse_classes_text(value, available_classes),
    )


def prompt_yes_no(prompt: str, default: bool = True) -> bool:
    """Obsługuje pytanie typu tak/nie z domyślną odpowiedzią."""

    suffix = "[T/n]" if default else "[t/N]"
    answer = input(f"{prompt} {suffix}: ").strip().lower()
    if not answer:
        return default
    return answer in {"t", "tak", "y", "yes"}


def run_cli_interactive(project_dir: Path) -> int:
    """
    Uruchamia interaktywny tryb terminalowy (tylko ranking).

    Przepływ jest prosty: wykryj lata, poproś o wybór, wylicz, pokaż, zapisz.
    """

    xlsx_path = project_dir / "data_new.xlsx"
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku: {xlsx_path}")

    print(f"Plik danych: {xlsx_path}")
    df = load_xlsx_data(xlsx_path)
    available_years = list_available_years_xlsx(df)

    if not available_years:
        print("Nie znaleziono żadnych sezonów w pliku.")
        return 1

    selected_years = prompt_for_years(available_years)
    categories = list_available_categories_for_years_xlsx(df, selected_years)
    if not categories:
        print("Brak kategorii dla wybranych lat.")
        return 1

    selected_category = prompt_for_category(categories)
    available_classes = list_available_classes_for_category_and_years_xlsx(
        df, selected_category, selected_years
    )
    selected_classes = prompt_for_classes(available_classes)
    result = build_new_ranking(
        file_path=xlsx_path,
        category=selected_category,
        years=selected_years,
        classes=selected_classes,
    )
    report = format_new_ranking_report(result)

    print()
    print(report)
    print()

    if prompt_yes_no("Zapisać ranking do pliku?", default=True):
        default_name = build_default_new_output_filename(result)
        suggested_path = project_dir / "txt" / default_name
        target = input(f"Ścieżka zapisu [{suggested_path}]: ").strip()
        output_path = Path(target) if target else suggested_path
        if not output_path.is_absolute() and len(output_path.parts) == 1:
            output_path = project_dir / "txt" / output_path
        saved_path = save_new_ranking_report(report, output_path)
        print(f"Zapisano do: {saved_path}")

    return 0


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
    parser.add_argument(
        "--config",
        default="config.txt",
        help="Ścieżka do pliku konfiguracyjnego (domyślnie: config.txt).",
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


if tk is not None:
    from app_gui import RankingApp


def main() -> None:
    """
    Wybiera tryb uruchomienia aplikacji.

    Kolejność decyzji jest następująca:
    1. jeśli podano argumenty obliczeń, uruchom tryb CLI z argumentów,
    2. jeśli wymuszono `--cli`, uruchom tryb interaktywny w terminalu,
    3. jeśli `tkinter` nie jest dostępny, przejdź do CLI,
    4. w przeciwnym razie uruchom GUI.
    """

    project_dir = Path(__file__).resolve().parent
    parser = build_argument_parser()
    args = parser.parse_args()

    # --- CLI: export progress ---
    if args.export_progress:
        from app_cli import run_export_progress
        return run_export_progress(args, project_dir)

    # --- CLI: plot ---
    if args.plot or args.list_pairs:
        from app_cli import run_plot
        return run_plot(args, project_dir)

    # --- CLI: ranking (existing logic) ---
    has_cli_arguments = bool(
        args.input_excel
        or args.category
        or args.years
        or args.classes
        or args.output
        or args.all_categories
    )

    if args.cli and not has_cli_arguments:
        raise SystemExit(run_cli_interactive(project_dir))

    if has_cli_arguments:
        raise SystemExit(run_new_cli_from_args(args, project_dir))

    if tk is None:
        print("Moduł tkinter nie jest dostępny. Uruchamiam tryb terminalowy.")
        raise SystemExit(run_cli_interactive(project_dir))

    app = RankingApp()
    app.mainloop()


if __name__ == "__main__":
    main()
