# videokb-mcp

[English](README.md) · **Polski**

Znajdź moment, w którym autor filmu pokazuje konkretną czynność. Wyszukiwarka SQLite FTS5 zwraca krótkie fragmenty napisów ze znacznikiem czasu w terminalu lub kliencie MCP.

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
