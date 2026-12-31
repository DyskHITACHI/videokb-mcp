# videokb-mcp

Bezzależnościowy serwer **MCP (stdio, czysty stdlib Pythona)** oraz lokalna baza wiedzy z transkrypcji YouTube oparta o **SQLite FTS5**.

Oszczędza tokeny kontekstu LLM: zamiast wklejać całe wielogodzinne transkrypcje do promptu, agent odpytuje lokalny indeks FTS5 i pobiera wyłącznie krótkie trafienia.

> **Język:** [English (README.md)](README.md) | Polski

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
