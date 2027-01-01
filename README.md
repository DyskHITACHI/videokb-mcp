# videokb-mcp

**English** · [Polski](README.pl.md)

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![MCP](https://img.shields.io/badge/MCP-2024--11--05-7C3AED)](https://modelcontextprotocol.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E.svg)](LICENSE)
[![CI](https://github.com/DyskHITACHI/videokb-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/DyskHITACHI/videokb-mcp/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/DyskHITACHI/videokb-mcp/badge)](https://scorecard.dev/viewer/?uri=github.com/DyskHITACHI/videokb-mcp)

Find the moment a video explains a specific step. Search indexed captions with SQLite FTS5 and return short, timestamped excerpts to your terminal or MCP client.

**I’m actively developing this project.** [Send me a question, bug report or idea](https://github.com/DyskHITACHI/videokb-mcp/issues/new?template=help.md) in English or Polish. Include the version, steps and expected result. Remove keys, addresses and personal details. [Report vulnerabilities privately](https://github.com/DyskHITACHI/videokb-mcp/security/advisories/new).

## What you can do

Index a tutorial you have permission to use. Search for a phrase, then open the matching timestamp to check the original explanation. A team could turn a training archive into a searchable reference without sending entire transcripts to a model.

| Problem | What to check |
| --- | --- |
| No results | Run `videokb stats`. Check for captions and try a shorter phrase in the transcript language. |
| MCP and CLI disagree | Point both to the same absolute VIDEOKB_DIR and restart the MCP client. |
| New video fails to index | Check `yt-dlp --version` and caption availability. A metadata entry may lack a transcript. |

## Features

- **Pure Python stdlib MCP server** (`videokb-mcp`) implementing JSON-RPC 2.0 over stdio — zero heavy SDK dependencies.
- **SQLite FTS5 full-text search** over local transcripts, titles, and auto-assigned categories.
- **On-demand ingestion** via `yt-dlp` (install separately for `add` / `ingest-batch`; searching an existing DB needs zero external packages).
- **4 MCP tools exposed to Claude Desktop, Claude Code, Codex, and compatible hosts:**
  - `video_kb_search(query, limit=10, category="")`
  - `video_kb_get_video(video_id, max_chars=6000)`
  - `video_kb_add_url(url)`
  - `video_kb_stats()`

## Quick Start

```bash
pip install -e .
pip install yt-dlp  # optional: needed only for ingesting new YouTube URLs

# Index a video into ~/.local/share/videokb/video_kb.sqlite (override with VIDEOKB_DIR)
videokb add "https://www.youtube.com/watch?v=<VIDEO_ID>"

# Search locally
videokb search "scarf seam" --limit 5
videokb search "scarf seam" --json # JSON output for scripts
```

### MCP Client Configuration

```json
{
  "mcpServers": {
    "video_kb": {
      "command": "videokb-mcp",
      "env": {
        "VIDEOKB_DIR": "/path/to/your/videokb-data"
      }
    }
  }
}
```

## Token-Savings Benchmark (Synthetic)

Run locally with zero dependencies:

```bash
python3 benchmarks/token_benchmark.py
```

Measured on a synthetic 50-video English corpus (token counts are rough `chars / 4` estimates):

| Strategy | Avg chars | Est. tokens | Reduction vs full corpus |
| --- | ---: | ---: | ---: |
| Full corpus (50 transcripts) | 322,240 | ~80,560 | — |
| Top 3 full transcripts | — | ~4,824 | 94.0% |
| `videokb-mcp` FTS5 excerpts (`limit=5`) | 1,189 | ~297 | **99.63%** (`93.84%` vs top 3) |

Average SQLite FTS5 query latency: **0.71 ms**.

## MCP Registry

A manifest for MCP Registry compatibility is included at [`server.json`](server.json).

## Testing

```bash
python3 -m unittest discover -s tests -v
```

## Copyright & Data Hygiene

This repository contains **code only** — no third-party video transcripts or pre-built databases are bundled. Always respect content creators' rights and YouTube's Terms of Service.

## License

[MIT License](LICENSE)
