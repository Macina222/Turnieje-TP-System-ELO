# Turnieje TP - System rankingu ELO

Ranking ELO par tańców polskich na podstawie `data_new.xlsx`.

## Instalacja

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`data_new.xlsx` nie jest w repo: wgraj go do katalogu projektu.

## Uruchamianie

```bash
python App.py                                              # GUI (bez tkinter: terminal)
python App.py --cli                                        # tryb interaktywny
python App.py --category V --years 2024-2025 --classes B A # ranking
python App.py --all-categories --years 2025                # raporty do txt/
python App.py --export-progress --category V --years 2025  # historia punktów do csv/
python App.py --list-pairs --category V --years 2025 --search "Kowalski"
python App.py --plot --category V --years 2025 --pair-id 123 --plot-output wykres.png
```

Pełna lista opcji: `python App.py --help`.

## Dane i algorytm

`data_new.xlsx` jest czytany z nagłówkiem w 4. wierszu. Wymagane kolumny to `season`,
`turnament code`, `turnament name`, `cat code`, `pair id`, `pair` i `rank`.

W turnieju każda para jest porównywana z każdą inną: niższa lokata to wygrana,
równa lokata to remis. Parametry `K`, `D` i startowe ELO klas (`defaultelo<KLASA>`)
są w `config.txt`.

## Testy

```bash
python -m unittest tests.test_new_ranking_service
```
