#!/usr/bin/env python3
"""video_kb_mcp.py — Minimal pure-stdlib stdio MCP server for VideoKB (SQLite FTS5).

Tools exposed to T3 Code / Codex / Claude / Gemini / Antigravity:
  - video_kb_search(query, limit=10, category="")
  - video_kb_get_video(video_id, max_chars=6000)
  - video_kb_add_url(url)
  - video_kb_stats()
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CLI = str(BASE_DIR / "cli.py")

TOOLS = [
    {
        "name": "video_kb_search",
        "description": "Search transcripts, titles, and categories across all indexed YouTube 3D printing / CAD / slicing / calibration videos (SQLite FTS5).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords to search (e.g. 'scarf seam', 'ironing', 'support z distance', 'kobra s1', 'flow ratio')."},
                "limit": {"type": "integer", "description": "Max hits to return (default 10).", "default": 10},
                "category": {"type": "string", "description": "Optional category substring filter.", "default": ""},
            },
            "required": ["query"],
        },
    },
    {
        "name": "video_kb_get_video",
        "description": "Get full metadata, chapters, summary, and transcript excerpt for a specific YouTube video ID from VideoKB.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "string", "description": "11-char YouTube video ID or URL."},
                "max_chars": {"type": "integer", "description": "Max transcript characters to return (default 6000).", "default": 6000},
            },
            "required": ["video_id"],
        },
    },
    {
        "name": "video_kb_add_url",
        "description": "Ingest a new YouTube video URL into VideoKB permanently (downloads metadata + transcript, categorizes, indexes into SQLite FTS5).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "YouTube video URL or 11-char ID."},
            },
            "required": ["url"],
        },
    },
    {
        "name": "video_kb_stats",
        "description": "Return VideoKB statistics: total videos, transcript coverage, total hours, top categories and channels.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]

def run_cli(args: list[str], timeout: int = 120) -> str:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([sys.executable, CLI, *args], capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace", env=env)
    out = (p.stdout or "").strip()
    err = (p.stderr or "").strip()
    if p.returncode != 0:
        return f"ERROR (rc={p.returncode}): {err or out}"
    return out or "(no output)"

def handle_call(name: str, args: dict) -> str:
    if name == "video_kb_search":
        cmd = ["search", str(args.get("query", "")), "--limit", str(int(args.get("limit", 10)))]
        if args.get("category"):
            cmd += ["--category", str(args["category"])]
        return run_cli(cmd, timeout=30)
    if name == "video_kb_get_video":
        return run_cli(["get", str(args.get("video_id", "")), "--max-chars", str(int(args.get("max_chars", 6000)))], timeout=30)
    if name == "video_kb_add_url":
        return run_cli(["add", str(args.get("url", ""))], timeout=120)
    if name == "video_kb_stats":
        return run_cli(["stats"], timeout=30)
    raise ValueError(f"Unknown tool: {name}")

def send(msg: dict) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()

def main() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        rid = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        if method == "initialize":
            send({
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "video-kb", "version": "1.0.0"},
                },
            })
        elif method.startswith("notifications/"):
            continue
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            try:
                text = handle_call(params.get("name", ""), params.get("arguments") or {})
                send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}]}})
            except Exception as e:
                send({"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [{"type": "text", "text": str(e)}]}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": rid, "result": {}})
        elif rid is not None:
            send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}})

if __name__ == "__main__":
    main()
