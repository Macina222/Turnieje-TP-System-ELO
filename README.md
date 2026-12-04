# Turnieje TP - System rankingu ELO

Kalkulator rankingu ELO dla par tańca polskich. Głównym punktem wejścia jest
`App.py` — centralne centrum sterowania aplikacją, obsługujące zarówno GUI
(jako `tkinter` Notebook z 3 zakładkami), jak i rozszerzone CLI.

## Aktualny Stan

- `App.py` uruchamia GUI w `tkinter` (3 zakładki Notebook), a bez `tkinter` lub z flagą `--cli` przechodzi do trybu terminalowego.
- Backend to `new_ranking_service.py`, który czyta `data_new.xlsx`.
- Aplikacja obsługuje filtry:
  - kategoria bazowa `I`-`VIII`,
  - jeden lub wiele sezonów,
  - jedna lub wiele klas, np. `B`, `A`, `S`, `OPEN`,
  - opcjonalny wybór innego pliku XLSX w GUI albo przez `--input-excel`.
- `new_progress_export.py` eksportuje historie zmian punktów do CSV.
- `new_pair_progress_plot.py` rysuje historie ELO par bezpośrednio z XLSX.
- Stary przepływ `rsc/` + `ranking_service.py` jest zachowany tylko jako legacy w `legacy/`.

## Struktura

```
Turnieje-TP-System-ELO/
├── App.py                          # Główna aplikacja GUI/CLI — centrum sterowania
├── app_gui.py                      # Moduł GUI z 3 zakładkami Notebook
├── app_cli.py                      # Handlery CLI dla rozszerzonych komend App.py
├── ranking_config.py               # Ujednolicona konfiguracja (EloConfig dataclass)
├── new_ranking_service.py          # Ranking, discovery, eksport, wykresy
├── new_progress_export.py          # Eksport CSV historii
├── new_pair_progress_plot.py       # Wykresy ELO par
├── data_new.xlsx                   # Domyślny plik danych (format legacy)
├── config.txt                      # Parametry algorytmu ELO: K, D, defaultELO
├── legacy/                         # Poprzednia wersja (rsc/, ranking_service.py)
└── tests/                          # Testy regresyjne
```

## Format `data_new.xlsx`

Arkusz jest czytany przez `pandas.read_excel(..., header=3)`. Wymagane kolumny:

```text
season
turnament code
turnament name
cat code
pair id
pair
rank
```

W pliku najnowsze turnieje mogą być na górze. Backend odwraca kolejność wierszy,
aby liczyć ranking chronologicznie od najstarszych wyników.

## Uruchamianie

### GUI (3 zakładki Notebook)

```bash
.venv/bin/python App.py
```

Zakładki:
1. **Ranking** — obliczanie rankingu ELO (filtry, zapis)
2. **Export CSV** — eksport historii zmian punktów do CSV (podgląd)
3. **Charts** — wykresy ELO par z listą par, filtrem, eksportem PNG

### CLI — Ranking

```bash
# Jedna kategoria
.venv/bin/python App.py --category V --years 2025 --classes B
.venv/bin/python App.py --category III --years 2022-2025 --classes A S --output ranking_iii.txt

# Wszystkie kategorie dostępne w latach
.venv/bin/python App.py --all-categories --years 2025 --output-dir txt

# Inny plik XLSX
.venv/bin/python App.py --input-excel path/to/dane.xlsx --category V --years 2025
```

### CLI — Eksport CSV historii

```bash
.venv/bin/python App.py --export-progress --category V --years 2025 --classes B
.venv/bin/python App.py --export-progress --category V --years 2024-2025 --classes B A --export-output progress_v.csv --delimiter ","
```

### CLI — Wykresy

```bash
# Lista par z filtrem
.venv/bin/python App.py --category V --years 2025 --list-pairs --search "Kowalski"

# Wykres dla pary (po ID) — zapis do PNG
.venv/bin/python App.py --plot --category V --years 2025 --pair-id 12345 --plot-output img/elo_12345.png

# Wykres dla pary (po nazwie) — pokaż okno
.venv/bin/python App.py --category V --years 2025 --plot --pair "JAN, ANNA" --show

# Wykres dla pary (po obu tancerzach)
.venv/bin/python App.py --plot --category V --years 2025 --tancerz1 "JAN" --tancerz2 "ANNA" --show
```

### Tryb interaktywny terminalowy (ranking)

```bash
.venv/bin/python App.py --cli
```

### Źródło danych

| Argument | Wartości | Opis |
|----------|----------|------|
| `--input-excel` | ścieżka | Plik XLSX (domyślnie `data_new.xlsx`) |
| `--config` | ścieżka | Plik konfiguracyjny (domyślnie `config.txt`) |

## Eksport Historii

```bash
.venv/bin/python App.py --export-progress --category V --years 2025
.venv/bin/python App.py --export-progress --category V --years 2024-2025 --classes B A --output progress_v.csv
```

CSV zawiera m.in. sezon, kolejność turnieju, kod i nazwę turnieju, kategorie,
klasę, lokatę, `pair_id`, nazwę pary oraz punkty przed i po turnieju.
Separator domyślny: `;` (konfigurowalny `--delimiter`).

## Wykresy

```bash
# Lista par
.venv/bin/python App.py --category V --years 2025 --list-pairs --search "Kowalski"

# Wykres do pliku / okno
.venv/bin/python App.py --plot --category V --years 2025 --pair-id 12345 --plot-output wykres.png
.venv/bin/python App.py --plot --category V --years 2025 --pair "JAN, ANNA" --show
```

## Algorytm

1. Para jest identyfikowana przez `pair id`.
2. Nowa para startuje z domyślnego ELO dla klasy z `config.txt`.
3. W obrębie jednego turnieju każda para jest porównywana z każdą inną parą.
4. Niższa lokata oznacza zwycięstwo, wyższą porażkę, taka sama lokata remis.
5. Zmiana punktów jest liczona klasycznym wzorem ELO z parametrami `K` i `D`.

Domyślne `config.txt`:

```text
K=50
D=250
defaulteloC=800
defaulteloB=900
defaulteloA=1000
defaulteloS=1100
defaulteloOPEN=950
```

## Testy

Testy aktualnego backendu używają standardowego `unittest`:

```bash
.venv/bin/python -m unittest tests.test_new_ranking_service
```

Szybki smoke test aplikacji CLI:

```bash
.venv/bin/python App.py --category V --years 2025 --classes B --output /tmp/ranking_smoke.txt
```
## Legacy

Poprzedni backend oparty o katalog `rsc/` zostaje w repozytorium jako punkt
odniesienia i zgodność wsteczna w `legacy/`. Nowe zmiany powinny trafić do ścieżki
`data_new.xlsx`/`new_ranking_service.py`, chyba że zadanie dotyczy wprost legacy.
