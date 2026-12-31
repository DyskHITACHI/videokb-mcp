# videokb-mcp

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![MCP](https://img.shields.io/badge/MCP-2024--11--05-7C3AED)](https://modelcontextprotocol.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E.svg)](LICENSE)
[![CI](https://github.com/DyskHITACHI/videokb-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/DyskHITACHI/videokb-mcp/actions/workflows/ci.yml)

**Zero-dependency Python stdlib stdio MCP server + SQLite FTS5 YouTube Video Knowledge Base.**

Instead of pasting entire multi-hour video transcripts into an LLM context window (burning tens of thousands of tokens per prompt), `videokb-mcp` indexes subtitles locally into SQLite FTS5 and lets AI agents query only the exact snippets they need.

> **Language:** English | [Polski (README.pl.md)](README.pl.md)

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

## Testing

```bash
python3 -m unittest discover -s tests -v
```

## Copyright & Data Hygiene

This repository contains **code only** — no third-party video transcripts or pre-built databases are bundled. Always respect content creators' rights and YouTube's Terms of Service.

## License

[MIT License](LICENSE)
