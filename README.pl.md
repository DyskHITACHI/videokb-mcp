# videokb-mcp

[English](README.md) · **Polski**

Znajdź moment, w którym autor filmu pokazuje konkretną czynność. Wyszukiwarka SQLite FTS5 zwraca krótkie fragmenty napisów ze znacznikiem czasu w terminalu lub kliencie MCP.

**Stale rozwijam ten projekt.** [Napisz do mnie na GitHubie](https://github.com/DyskHITACHI/videokb-mcp/issues/new?template=help.md) po polsku lub angielsku. Podaj wersję, kroki i oczekiwany wynik. Usuń z logów klucze, adresy i dane osobowe. [Luki bezpieczeństwa zgłoś prywatnie](https://github.com/DyskHITACHI/videokb-mcp/security/advisories/new).

## Jak wykorzystać projekt

Dodaj poradnik, do którego masz prawa. Wyszukaj frazę i sprawdź wskazany fragment nagrania. Zespół może w ten sposób przeszukiwać bibliotekę szkoleń bez wysyłania całych transkrypcji do modelu.

| Problem | Co sprawdzić |
| --- | --- |
| Brak wyników | Uruchom `videokb stats`. Sprawdź napisy i wpisz krótszą frazę w ich języku. |
| MCP i CLI zwracają inne dane | Ustaw tę samą pełną ścieżkę VIDEOKB_DIR i uruchom klienta MCP ponownie. |
| Nie można dodać filmu | Sprawdź `yt-dlp --version` i dostępność napisów. Sam wpis w katalogu może nie mieć transkrypcji. |

## Szybki start

```bash
pip install -e .
videokb add "https://www.youtube.com/watch?v=<VIDEO_ID>"
videokb search "scarf seam" --limit 5
videokb search "scarf seam" --json # wynik JSON do skryptów
```

Repozytorium zawiera **wyłącznie kod** (bez transkrypcji ani bazy SQLite).

## Benchmark oszczędności tokenów (syntetyczny)

Uruchom lokalnie bez zależności:

```bash
python3 benchmarks/token_benchmark.py
```

Wynik dla syntetycznego zbioru 50 angielskich transkrypcji (szacunek `chars / 4`):

| Strategia | Śr. znaków | Szac. tokeny | Redukcja vs cały zbiór |
| --- | ---: | ---: | ---: |
| Cały zbiór (50 transkrypcji) | 322 240 | ~80 560 | — |
| Top 3 pełne transkrypcje | — | ~4 824 | 94,0% |
| `videokb-mcp` FTS5 (`limit=5`) | 1 189 | ~297 | **99,63%** (`93,84%` vs top 3) |

Średni czas zapytania SQLite FTS5: **0,71 ms**. Manifest dla MCP Registry: [`server.json`](server.json).

## Testy

```bash
python3 -m unittest discover -s tests -v
```

## Licencja

[MIT License](LICENSE)
