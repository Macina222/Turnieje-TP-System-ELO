#!/usr/bin/env python3
"""
Interfejs graficzny aplikacji Turnieje TP - System ELO.

Główne okno z 3 zakładkami Notebook:
1. Ranking      — obliczanie rankingu ELO
2. Export CSV   — eksport historii zmian punktów do CSV
3. Charts       — wykresy ELO par

Obliczenia: new_ranking_service.py, wykresy: new_pair_progress_plot.py.
"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from new_ranking_service import (
    build_default_new_output_filename,
    build_new_progress_export,
    build_new_ranking,
    format_new_ranking_report,
    list_available_categories_for_years_xlsx,
    list_available_years_xlsx,
    load_xlsx_data,
    parse_years_text,
    save_new_progress_csv,
    save_new_ranking_report,
)

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.figure import Figure

    from new_pair_progress_plot import (
        build_progress_rows,
        draw_pair_progress,
        filter_pair_catalog,
        resolve_pair_series,
        unique_pairs,
    )
    PLOT_AVAILABLE = True
except ImportError as exc:
    PLOT_AVAILABLE = False
    print(f"Ostrzeżenie: Wykresy niedostępne: {exc}", file=sys.stderr)


class ToolTip:
    """Prosty tooltip dla widgetów Tkinter."""

    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget = widget
        self.text = text
        self.tip_window = None
        widget.bind("<Enter>", self._on_enter)
        widget.bind("<Leave>", self._on_leave)

    def _on_enter(self, _event=None) -> None:
        self._show_tip()

    def _on_leave(self, _event=None) -> None:
        self._hide_tip()

    def _show_tip(self) -> None:
        if self.tip_window or not self.text:
            return
        x, y, _, cy = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + cy + 25
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(
            tw,
            text=self.text,
            justify=tk.LEFT,
            background="#ffffe0",
            relief=tk.SOLID,
            borderwidth=1,
            font=("tahoma", 8, "normal"),
        )
        label.pack(ipadx=1)

    def _hide_tip(self) -> None:
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None


class BaseTab(ttk.Frame):
    """Bazowa klasa dla zakładek z pomocniczymi metodami UI."""

    def __init__(self, parent: tk.Widget, project_dir: Path) -> None:
        super().__init__(parent)
        self.project_dir = Path(project_dir).resolve()

    def make_labeled_entry(
        self,
        parent: tk.Widget,
        label_text: str,
        default_value: str = "",
        tooltip: str | None = None,
        width: int = 40,
    ) -> tuple[ttk.Label, ttk.Entry]:
        """Tworzy etykietę i pole tekstowe w jednym wierszu."""
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=2)
        label = ttk.Label(row, text=label_text, width=18)
        label.pack(side=tk.LEFT)
        var = tk.StringVar(value=default_value)
        entry = ttk.Entry(row, textvariable=var, width=width)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        if tooltip:
            ToolTip(entry, tooltip)
        # Store var on entry to prevent garbage collection
        entry._string_var = var
        return label, entry

    def make_button(
        self,
        parent: tk.Widget,
        text: str,
        command,
        tooltip: str | None = None,
    ) -> ttk.Button:
        btn = ttk.Button(parent, text=text, command=command)
        btn.pack(side=tk.LEFT, padx=4)
        if tooltip:
            ToolTip(btn, tooltip)
        return btn

    def make_status_label(self, parent: tk.Widget) -> ttk.Label:
        status = ttk.Label(parent, text="", foreground="gray")
        status.pack(side=tk.LEFT, padx=4)
        return status

    def show_error(self, message: str) -> None:
        messagebox.showerror("Błąd", message)

    def show_info(self, message: str) -> None:
        messagebox.showinfo("Info", message)

    def _pick_file(self, entry: ttk.Entry, filetypes: list[tuple[str, str]]) -> None:
        path = filedialog.askopenfilename(filetypes=filetypes)
        if path:
            entry.delete(0, tk.END)
            entry.insert(0, path)

    def _refresh_discovery(self) -> None:
        """Wykrywa lata i kategorie w pliku XLSX i wypełnia filtry."""
        try:
            xlsx_path = Path(self.xlsx_entry.get())
            if not xlsx_path.is_file():
                self.show_error(f"Nie znaleziono pliku: {xlsx_path}")
                return
            df = load_xlsx_data(xlsx_path)
            self.available_years = list_available_years_xlsx(df)
            self.category_combo["values"] = list_available_categories_for_years_xlsx(df)
            self.status_label.config(
                text=f"Dostępne lata: {', '.join(map(str, self.available_years))}"
            )
            if self.available_years:
                self.years_var.set(str(self.available_years[0]))
            else:
                self.years_var.set("all")
        except Exception as exc:  # noqa: BLE001
            self.show_error(str(exc))

    def _parse_years(self) -> list[int]:
        """Lata z pola tekstowego; puste = wszystkie. ValueError dla złych lat."""
        return parse_years_text(self.years_var.get() or "all", self.available_years)

    def _parse_classes(self) -> list[str] | None:
        """Klasy z pola tekstowego; puste albo 'all' = wszystkie (None)."""
        text = self.classes_var.get().strip()
        if text.lower() in {"", "all", "wszystkie", "*"}:
            return None
        return [c.strip().upper() for c in text.replace(";", ",").split(",") if c.strip()]


class RankingTab(BaseTab):
    """Zakładka 1: Obliczanie rankingu ELO."""

    def __init__(self, parent: tk.Widget, project_dir: Path) -> None:
        super().__init__(parent, project_dir)
        self.available_years: list[int] = []
        self._build_widgets()

    def _build_widgets(self) -> None:
        # XLSX path
        self.source_frame = ttk.Frame(self)
        self.source_frame.pack(fill=tk.X, padx=10, pady=2)
        self.xlsx_entry = self.make_labeled_entry(
            self.source_frame,
            "Plik XLSX:",
            str(self.project_dir / "data_new.xlsx"),
            tooltip="Ścieżka do pliku z danymi (data_new.xlsx)",
        )[1]
        ttk.Button(
            self.source_frame,
            text="Przeglądaj...",
            command=lambda: self._pick_file(
                self.xlsx_entry,
                [("Excel files", "*.xlsx"), ("All files", "*.*")],
            ),
        ).pack(side=tk.LEFT, padx=4)

        # Filters
        filters_frame = ttk.LabelFrame(self, text="Filtry", padding=10)
        filters_frame.pack(fill=tk.X, padx=10, pady=5)

        # Years
        years_row = ttk.Frame(filters_frame)
        years_row.pack(fill=tk.X, pady=2)
        ttk.Label(years_row, text="Lata:", width=18).pack(side=tk.LEFT)
        self.years_var = tk.StringVar()
        self.years_entry = ttk.Entry(years_row, textvariable=self.years_var, width=40)
        self.years_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ToolTip(self.years_entry, "Np. 2024,2025 albo 2021-2025 albo 'all'")
        ttk.Button(years_row, text="Wszystkie", command=self._select_all_years).pack(side=tk.LEFT, padx=4)

        # Category
        cat_row = ttk.Frame(filters_frame)
        cat_row.pack(fill=tk.X, pady=2)
        ttk.Label(cat_row, text="Kategoria:", width=18).pack(side=tk.LEFT)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(cat_row, textvariable=self.category_var, width=20)
        self.category_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Classes
        class_row = ttk.Frame(filters_frame)
        class_row.pack(fill=tk.X, pady=2)
        ttk.Label(class_row, text="Klasy:", width=18).pack(side=tk.LEFT)
        self.classes_var = tk.StringVar()
        self.classes_entry = ttk.Entry(class_row, textvariable=self.classes_var, width=40)
        self.classes_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ToolTip(self.classes_entry, "Np. B,A,S albo 'all' (puste = wszystkie)")

        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        self.make_button(
            btn_frame, "Odśwież dane", self._refresh_discovery,
            tooltip="Wykryj dostępne lata, kategorie i klasy",
        )
        self.make_button(
            btn_frame, "Oblicz ranking", self._calculate_ranking,
            tooltip="Wygeneruj ranking ELO dla wybranych filtrów",
        )
        self.make_button(
            btn_frame, "Zapisz raport", self._save_report,
            tooltip="Zapisz raport rankingu do pliku .txt",
        )
        self.status_label = self.make_status_label(btn_frame)

        # Results
        result_frame = ttk.LabelFrame(self, text="Wynik", padding=10)
        result_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.result_text = tk.Text(result_frame, wrap=tk.WORD, font=("consolas", 10))
        scrollbar = ttk.Scrollbar(result_frame, command=self.result_text.yview)
        self.result_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.result_text.pack(fill=tk.BOTH, expand=True)

        # State
        self.last_result = None
        self._refresh_discovery()

    def _select_all_years(self) -> None:
        self.years_var.set("all")

    def _calculate_ranking(self) -> None:
        category = self.category_var.get().strip().upper() or None
        try:
            years = self._parse_years()
            classes = self._parse_classes()
            if not category:
                self.show_error("Wybierz kategorię.")
                return
            result = build_new_ranking(
                file_path=Path(self.xlsx_entry.get()),
                years=years,
                category=category,
                classes=classes,
            )
            report = format_new_ranking_report(result)
            self.last_result = result

            self.result_text.delete("1.0", tk.END)
            self.result_text.insert("1.0", report)
            self.status_label.config(text="Ranking obliczony.")
        except Exception as exc:  # noqa: BLE001
            self.show_error(str(exc))

    def _save_report(self) -> None:
        if self.last_result is None:
            self.show_error("Najpierw oblicz ranking.")
            return
        try:
            default_name = build_default_new_output_filename(self.last_result)
            path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                initialfile=default_name,
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            )
            if not path:
                return
            save_new_ranking_report(
                format_new_ranking_report(self.last_result), Path(path)
            )
            self.show_info(f"Zapisano: {path}")
        except Exception as exc:  # noqa: BLE001
            self.show_error(str(exc))


class ExportCSVTab(BaseTab):
    """Zakładka 2: Eksport historii zmian punktów do CSV."""

    def __init__(self, parent: tk.Widget, project_dir: Path) -> None:
        super().__init__(parent, project_dir)
        self.available_years: list[int] = []
        self._build_widgets()

    def _build_widgets(self) -> None:
        # XLSX path
        self.source_frame = ttk.Frame(self)
        self.source_frame.pack(fill=tk.X, padx=10, pady=2)
        self.xlsx_entry = self.make_labeled_entry(
            self.source_frame,
            "Plik XLSX:",
            str(self.project_dir / "data_new.xlsx"),
        )[1]
        ttk.Button(
            self.source_frame,
            text="Przeglądaj...",
            command=lambda: self._pick_file(
                self.xlsx_entry,
                [("Excel files", "*.xlsx"), ("All files", "*.*")],
            ),
        ).pack(side=tk.LEFT, padx=4)

        # Filters
        filters_frame = ttk.LabelFrame(self, text="Filtry", padding=10)
        filters_frame.pack(fill=tk.X, padx=10, pady=5)

        # Years
        years_row = ttk.Frame(filters_frame)
        years_row.pack(fill=tk.X, pady=2)
        ttk.Label(years_row, text="Lata:", width=18).pack(side=tk.LEFT)
        self.years_var = tk.StringVar()
        self.years_entry = ttk.Entry(years_row, textvariable=self.years_var, width=40)
        self.years_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ToolTip(self.years_entry, "Np. 2024,2025 albo 2021-2025 albo 'all'")

        # Category
        cat_row = ttk.Frame(filters_frame)
        cat_row.pack(fill=tk.X, pady=2)
        ttk.Label(cat_row, text="Kategoria:", width=18).pack(side=tk.LEFT)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(cat_row, textvariable=self.category_var, width=20)
        self.category_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Classes
        class_row = ttk.Frame(filters_frame)
        class_row.pack(fill=tk.X, pady=2)
        ttk.Label(class_row, text="Klasy:", width=18).pack(side=tk.LEFT)
        self.classes_var = tk.StringVar()
        self.classes_entry = ttk.Entry(class_row, textvariable=self.classes_var, width=40)
        self.classes_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ToolTip(self.classes_entry, "Np. B,A,S albo 'all' (puste = wszystkie)")

        # Output
        out_frame = ttk.LabelFrame(self, text="Wyjście", padding=10)
        out_frame.pack(fill=tk.X, padx=10, pady=5)

        self.output_entry = self.make_labeled_entry(
            out_frame,
            "Plik CSV:",
            str(self.project_dir / "csv" / "progress.csv"),
            tooltip="Ścieżka pliku wyjściowego CSV",
        )[1]
        ttk.Button(
            out_frame,
            text="Przeglądaj...",
            command=lambda: self._pick_output(),
        ).pack(side=tk.LEFT, padx=4)

        # Delimiter
        del_row = ttk.Frame(out_frame)
        del_row.pack(fill=tk.X, pady=2)
        ttk.Label(del_row, text="Separator:", width=18).pack(side=tk.LEFT)
        self.delimiter_var = tk.StringVar(value=";")
        ttk.Combobox(
            del_row,
            textvariable=self.delimiter_var,
            values=[";", ",", "\t"],
            width=10,
        ).pack(side=tk.LEFT)

        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        self.make_button(btn_frame, "Odśwież", self._refresh_discovery)
        self.make_button(btn_frame, "Eksportuj CSV", self._export_csv)
        self.status_label = self.make_status_label(btn_frame)

        # Preview
        preview_frame = ttk.LabelFrame(self, text="Podgląd", padding=10)
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.preview_text = tk.Text(preview_frame, wrap=tk.WORD, font=("consolas", 9))
        scrollbar = ttk.Scrollbar(preview_frame, command=self.preview_text.yview)
        self.preview_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.preview_text.pack(fill=tk.BOTH, expand=True)

        self._refresh_discovery()

    def _pick_output(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile="progress.csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if path:
            self.output_entry.delete(0, tk.END)
            self.output_entry.insert(0, path)

    def _export_csv(self) -> None:
        category = self.category_var.get().strip().upper() or None
        output_path = Path(self.output_entry.get())
        delimiter = self.delimiter_var.get()

        if not output_path.parent.exists():
            output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            years = self._parse_years()
            classes = self._parse_classes()
            if not category:
                self.show_error("Wybierz kategorię.")
                return
            result = build_new_progress_export(
                file_path=Path(self.xlsx_entry.get()),
                years=years,
                category=category,
                classes=classes,
            )
            saved_path = save_new_progress_csv(result, output_path, delimiter=delimiter)
            self.status_label.config(text=f"Zapisano: {saved_path}")
            self._preview_csv(saved_path)
        except Exception as exc:  # noqa: BLE001
            self.show_error(str(exc))

    def _preview_csv(self, path: Path) -> None:
        try:
            with path.open(encoding="utf-8") as handle:
                lines = handle.readlines()[:50]
            self.preview_text.delete("1.0", tk.END)
            self.preview_text.insert("1.0", "".join(lines))
        except Exception:  # noqa: BLE001
            pass


class ChartsTab(BaseTab):
    """Zakładka 3: Wykresy ELO par."""

    def __init__(self, parent: tk.Widget, project_dir: Path) -> None:
        super().__init__(parent, project_dir)
        self.available_years: list[int] = []
        self.progress_rows: list[dict[str, str]] = []
        if not PLOT_AVAILABLE:
            ttk.Label(self, text="Moduł wykresów niedostępny.").pack(padx=20, pady=20)
            return
        self._build_widgets()

    def _build_widgets(self) -> None:
        # XLSX path
        self.source_frame = ttk.Frame(self)
        self.source_frame.pack(fill=tk.X, padx=10, pady=2)
        self.xlsx_entry = self.make_labeled_entry(
            self.source_frame,
            "Plik XLSX:",
            str(self.project_dir / "data_new.xlsx"),
        )[1]
        ttk.Button(
            self.source_frame,
            text="Przeglądaj...",
            command=lambda: self._pick_file(
                self.xlsx_entry,
                [("Excel files", "*.xlsx"), ("All files", "*.*")],
            ),
        ).pack(side=tk.LEFT, padx=4)

        # Filters
        filters_frame = ttk.LabelFrame(self, text="Filtry", padding=10)
        filters_frame.pack(fill=tk.X, padx=10, pady=5)

        # Years
        years_row = ttk.Frame(filters_frame)
        years_row.pack(fill=tk.X, pady=2)
        ttk.Label(years_row, text="Lata:", width=18).pack(side=tk.LEFT)
        self.years_var = tk.StringVar()
        self.years_entry = ttk.Entry(years_row, textvariable=self.years_var, width=40)
        self.years_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ToolTip(self.years_entry, "Np. 2024,2025 albo 2021-2025 albo 'all'")

        # Category
        cat_row = ttk.Frame(filters_frame)
        cat_row.pack(fill=tk.X, pady=2)
        ttk.Label(cat_row, text="Kategoria:", width=18).pack(side=tk.LEFT)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(cat_row, textvariable=self.category_var, width=20)
        self.category_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Classes
        class_row = ttk.Frame(filters_frame)
        class_row.pack(fill=tk.X, pady=2)
        ttk.Label(class_row, text="Klasy:", width=18).pack(side=tk.LEFT)
        self.classes_var = tk.StringVar()
        self.classes_entry = ttk.Entry(class_row, textvariable=self.classes_var, width=40)
        self.classes_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ToolTip(self.classes_entry, "Np. B,A,S albo 'all' (puste = wszystkie)")

        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)
        self.make_button(btn_frame, "Odśwież dane", self._refresh_discovery)
        self.make_button(btn_frame, "Załaduj pary", self._load_pairs, tooltip="Załaduj listę par dla filtrów")
        self.status_label = self.make_status_label(btn_frame)

        # Pair selection
        pair_frame = ttk.LabelFrame(self, text="Wybór par", padding=10)
        pair_frame.pack(fill=tk.X, padx=10, pady=5)

        pair_list_frame = ttk.Frame(pair_frame)
        pair_list_frame.pack(fill=tk.BOTH, expand=True)

        self.pair_listbox = tk.Listbox(pair_list_frame, selectmode=tk.EXTENDED, height=8)
        pair_scroll = ttk.Scrollbar(pair_list_frame, command=self.pair_listbox.yview)
        self.pair_listbox.configure(yscrollcommand=pair_scroll.set)
        pair_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.pair_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        search_row = ttk.Frame(pair_frame)
        search_row.pack(fill=tk.X, pady=2)
        ttk.Label(search_row, text="Szukaj:", width=10).pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search_row, textvariable=self.search_var, width=30)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.search_entry.bind("<KeyRelease>", self._filter_pairs)

        # Plot options
        opt_frame = ttk.LabelFrame(self, text="Opcje wykresu", padding=10)
        opt_frame.pack(fill=tk.X, padx=10, pady=5)

        self.show_plot_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt_frame, text="Pokaż wykres", variable=self.show_plot_var).pack(side=tk.LEFT, padx=4)

        self.save_plot_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt_frame, text="Zapisz do pliku", variable=self.save_plot_var).pack(side=tk.LEFT, padx=4)

        self.output_entry = self.make_labeled_entry(
            opt_frame,
            "Plik PNG:",
            str(self.project_dir / "img" / "wykres.png"),
            tooltip="Ścieżka zapisu wykresu PNG",
        )[1]
        ttk.Button(
            opt_frame,
            text="Przeglądaj...",
            command=self._pick_output,
        ).pack(side=tk.LEFT, padx=4)

        # Plot button
        plot_btn_frame = ttk.Frame(self)
        plot_btn_frame.pack(fill=tk.X, padx=10, pady=10)
        self.make_button(
            plot_btn_frame, "Rysuj wykres", self._draw_plot,
            tooltip="Narysuj wykres dla wybranych par",
        )

        self._refresh_discovery()

    def _pick_output(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            initialfile="wykres.png",
            filetypes=[("PNG files", "*.png"), ("All files", "*.*")],
        )
        if path:
            self.output_entry.delete(0, tk.END)
            self.output_entry.insert(0, path)

    def _load_pairs(self) -> None:
        category = self.category_var.get().strip().upper() or None
        try:
            years = self._parse_years()
            classes = self._parse_classes()
            if not category:
                self.show_error("Wybierz kategorię.")
                return
            rows = build_progress_rows(
                Path(self.xlsx_entry.get()),
                years,
                category,
                classes,
            )

            self.progress_rows = rows
            self._populate_pair_list(rows)
            self.status_label.config(text=f"Załadowano {len(rows)} wierszy historii.")
        except Exception as exc:  # noqa: BLE001
            self.show_error(str(exc))

    def _populate_pair_list(self, rows: list[dict[str, str]]) -> None:
        pairs = unique_pairs(rows)
        self.pair_catalog = pairs
        self.pair_listbox.delete(0, tk.END)
        for pair in pairs:
            self.pair_listbox.insert(
                tk.END,
                f"{pair['para']} | występy: {pair['wystepy']}"
            )

    def _filter_pairs(self, _event=None) -> None:
        if not hasattr(self, "pair_catalog"):
            return
        search_text = self.search_var.get().strip()
        filtered = filter_pair_catalog(self.pair_catalog, search_text)
        self.pair_listbox.delete(0, tk.END)
        for pair in filtered:
            self.pair_listbox.insert(
                tk.END,
                f"{pair['para']} | występy: {pair['wystepy']}"
            )

    def _draw_plot(self) -> None:
        if not self.progress_rows:
            self.show_error("Najpierw załaduj pary.")
            return

        selected_indices = self.pair_listbox.curselection()
        if not selected_indices:
            self.show_error("Wybierz przynajmniej jedną parę z listy.")
            return

        selected_pairs = []
        for idx in selected_indices:
            item_text = self.pair_listbox.get(idx)
            pair_name = item_text.split(" | ")[0]
            selected_pairs.append(pair_name)

        output_path = Path(self.output_entry.get()) if self.save_plot_var.get() else None
        try:
            pair_series = resolve_pair_series(
                rows=self.progress_rows,
                pair_names=selected_pairs,
                pair_ids=[],
                dancer_1=None,
                dancer_2=None,
            )
            # Figure bez pyplot: nie miesza się z pętlą zdarzeń Tk.
            fig = Figure()
            draw_pair_progress(
                fig,
                pair_series,
                Path(self.xlsx_entry.get()),
                self.project_dir / "config.txt",
            )
            if output_path:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                fig.savefig(output_path, dpi=160, bbox_inches="tight")
        except Exception as exc:  # noqa: BLE001
            self.show_error(str(exc))
            return

        if self.show_plot_var.get():
            self._show_chart_window(fig, selected_pairs)
        self.status_label.config(
            text=f"Zapisano wykres: {output_path}" if output_path else "Wykres wygenerowany."
        )

    def _show_chart_window(self, fig, pair_names: list[str]) -> None:
        """Pokazuje wykres matplotlib w nowym oknie tkinter."""
        chart_window = tk.Toplevel(self)
        chart_window.title(f"Wykres ELO: {', '.join(pair_names[:2])}{'...' if len(pair_names) > 2 else ''}")
        chart_window.geometry("1000x700")

        canvas = FigureCanvasTkAgg(fig, master=chart_window)
        canvas.draw()
        toolbar = NavigationToolbar2Tk(canvas, chart_window)
        toolbar.update()
        toolbar.pack(side=tk.BOTTOM, fill=tk.X)
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)


class RankingApp:
    """Główne okno aplikacji z Notebookiem zakładek."""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Turnieje TP - System ELO")
        self.root.geometry("900x750")

        # Style
        style = ttk.Style()
        style.theme_use("clam")

        self.project_dir = Path(__file__).resolve().parent

        # Notebook
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Tabs
        self.ranking_tab = RankingTab(self.notebook, self.project_dir)
        self.export_tab = ExportCSVTab(self.notebook, self.project_dir)
        self.charts_tab = ChartsTab(self.notebook, self.project_dir)

        self.notebook.add(self.ranking_tab, text="1. Ranking")
        self.notebook.add(self.export_tab, text="2. Export CSV")
        self.notebook.add(self.charts_tab, text="3. Charts")

        # Status bar
        self.status_bar = ttk.Label(
            self.root, text="Gotowy", relief=tk.SUNKEN, anchor=tk.W
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def mainloop(self) -> None:
        self.root.mainloop()

    def quit(self) -> None:
        self.root.quit()


def main() -> None:
    """Punkt wejścia GUI."""
    app = RankingApp()
    app.mainloop()


if __name__ == "__main__":
    main()
