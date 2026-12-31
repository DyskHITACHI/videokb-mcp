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
```

Repozytorium zawiera **wyłącznie kod** (bez transkrypcji ani bazy SQLite).

## Testy

```bash
python3 -m unittest discover -s tests -v
```

## Licencja

[MIT License](LICENSE)
