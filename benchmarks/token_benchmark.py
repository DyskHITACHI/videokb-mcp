#!/usr/bin/env python3
"""Reproducible synthetic benchmark comparing full transcript context vs SQLite FTS5 search.

Measures character count, approximate token count (chars / 4), and query latency
against a temporary SQLite FTS5 index built with synthetic tutorial transcripts.
Zero network calls, zero third-party data.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import time
from pathlib import Path


TOPICS = [
    ("scarf-seam", "Scarf Joint Seam Tuning", "How to reduce visible Z-seams on curved outer walls using scarf joint length, start height, and steady outer wall speed without raising minimum layer time."),
    ("aux-fan-warp", "Aux Fan Anti-Warping Guide", "Why strong right-side auxiliary cooling lifts corners on wide flat PLA parts. Keep aux fan at 0 to 20 percent, bed at 60 C, and add mouse ears on exposed corners."),
    ("flow-pa", "Pressure Advance and Flow Ratio", "Recommended calibration order for a new filament spool: dry first, temperature tower, max volumetric speed, pressure advance pattern, flow ratio, and retraction."),
    ("tree-supports", "Thin Overhang Tree Supports", "Avoid loose Z gap on slender hooks and cantilevers. Use top Z distance around one layer height (0.20 to 0.24 mm), XY 0.35 to 0.40 mm, and stronger tree branches."),
    ("layer-sheen", "Eliminating Gloss Banding", "Prevent alternating shiny and matte bands by disabling infill combination, locking nozzle temperature, capping max volumetric speed, and keeping outer wall speed constant."),
]

FILLER_PARAGRAPH = (
    "In practical testing, document one parameter change at a time so before-and-after "
    "results stay comparable across spools, ambient temperatures, and build plates. "
    "Record nozzle size, layer height, material dry time, and cooling fan percentage "
    "before slicing the next calibration coupon or mechanical test bracket. "
)


def make_transcript(video_idx: int, topic_slug: str, title: str, key_note: str) -> str:
    sections = []
    for seg in range(18):
        ts = f"[{seg // 6:02d}:{(seg % 6) * 10:02d}]"
        if seg == 7:
            sections.append(f"{ts} Video #{video_idx} ({topic_slug}): {key_note}")
        else:
            sections.append(f"{ts} Section {seg} for {title}. {FILLER_PARAGRAPH}")
    return "\n".join(sections)


def approx_tokens(text: str) -> int:
    # Conservative rough estimate for English text (~4 chars/token)
    return max(1, (len(text) + 3) // 4)


def run_benchmark(num_videos: int = 50, snippet_limit: int = 5) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "bench.sqlite"
        conn = sqlite3.connect(db_path)
        conn.execute(
            "CREATE VIRTUAL TABLE transcripts_fts USING fts5(video_id, title, body)"
        )
        all_bodies: list[str] = []
        for i in range(num_videos):
            slug, title, note = TOPICS[i % len(TOPICS)]
            vid = f"vid{i:04d}"
            body = make_transcript(i, slug, f"{title} #{i}", note)
            all_bodies.append(body)
            conn.execute(
                "INSERT INTO transcripts_fts(video_id, title, body) VALUES (?, ?, ?)",
                (vid, f"{title} #{i}", body),
            )
        conn.commit()

        queries = [
            "scarf joint seam",
            "aux fan mouse ears",
            "pressure advance calibration",
            "top Z distance tree branches",
            "infill combination gloss banding",
        ]

        full_corpus_chars = sum(len(b) for b in all_bodies)
        top3_full_chars = sum(len(b) for b in all_bodies[:3])

        snippet_chars_list: list[int] = []
        latencies_ms: list[float] = []
        for q in queries:
            t0 = time.perf_counter()
            rows = conn.execute(
                """
                SELECT video_id, title, snippet(transcripts_fts, 2, '', '', ' ... ', 32)
                FROM transcripts_fts
                WHERE transcripts_fts MATCH ?
                LIMIT ?
                """,
                (q, snippet_limit),
            ).fetchall()
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            payload = "\n".join(f"{vid} | {title}: {snip}" for vid, title, snip in rows)
            snippet_chars_list.append(len(payload))

        conn.close()

    avg_snippet_chars = round(sum(snippet_chars_list) / len(snippet_chars_list))
    full_tokens = round(full_corpus_chars / 4)
    top3_tokens = round(top3_full_chars / 4)
    avg_snippet_tokens = round(avg_snippet_chars / 4)
    return {
        "videos": num_videos,
        "queries": len(queries),
        "snippet_limit": snippet_limit,
        "full_corpus_chars": full_corpus_chars,
        "full_corpus_approx_tokens": full_tokens,
        "top3_full_transcripts_approx_tokens": top3_tokens,
        "fts5_avg_excerpt_chars": avg_snippet_chars,
        "fts5_avg_excerpt_approx_tokens": avg_snippet_tokens,
        "reduction_vs_full_corpus_pct": round((1 - avg_snippet_tokens / full_tokens) * 100, 2),
        "reduction_vs_top3_pct": round((1 - avg_snippet_tokens / top3_tokens) * 100, 2),
        "avg_query_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 3),
        "note": "Token counts are rough estimates (chars / 4) on a synthetic 50-video English corpus.",
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
