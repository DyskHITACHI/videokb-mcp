#!/usr/bin/env python3
"""video_kb.py — Persistent searchable YouTube Video Knowledge Base (SQLite FTS5).

Supports:
  ingest-batch <urls_json> [--workers 4] [--retry-failed]
  add <url>
  search "<query>" [--limit 10] [--category CAT]
  get <video_id> [--max-chars 6000]
  stats
  export-md
  categorize
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

BASE_DIR = Path(os.environ.get("VIDEOKB_DIR", str(Path.home() / ".local" / "share" / "videokb")))
RAW_DIR = BASE_DIR / "raw"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"
DB_PATH = BASE_DIR / "video_kb.sqlite"
PRIOR_DIR = Path(os.environ.get("VIDEOKB_PRIOR_DIR", "")) if os.environ.get("VIDEOKB_PRIOR_DIR") else None

_print_lock = threading.Lock()
_db_lock = threading.Lock()

CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("Kobra S1 / Anycubic / ACE Pro", ["kobra s1", "kobra 3", "kobra", "anycubic", "ace pro", "rinkhals", "mainsail"]),
    ("Kalibracja i przepływ", ["calibrat", "kalibrac", "flow rate", "flow ratio", "pressure advance", "k-value", "max volumetric", "volumetric", "retraction", "retrakc", "temp tower", "temperature tower", "first layer", "pierwsza warstwa", "z-offset", "z offset", "pid", "input shaper"]),
    ("Gładkość, szwy i ironing", ["smooth", "gładk", "layer line", "linie warstw", "ironing", "prasow", "seam", "scarf", "szew", "variable layer", "adaptive layer", "resolution", "rozdzielcz", "slice gap", "arc fitting", "wall order", "outer wall", "fuzzy skin", "avoid crossing", "zebra", "sheen", "gloss", "matte", "matow"]),
    ("Podpory i nawisy", ["support", "podpor", "overhang", "nawis", "bridge", "most", "tree support", "snug", "interface", "z distance"]),
    ("Wypełnienie i wytrzymałość", ["infill", "wypełnien", "gyroid", "cubic", "lightning", "grid", "rectilinear", "strength", "wytrzymał", "strong", "wall loop", "perimeter", "anisotrop", "brick layer", "stagger", "non-planar"]),
    ("Slicer (Orca / Bambu / Anycubic)", ["orca slicer", "orcaslicer", "bambu studio", "prusaslicer", "slicer setting", "ustawienia slicer", "modifier", "modyfikator", "arachne", "classic wall", "classic"]),
    ("CAD / Projektowanie 3D / Drukowalność", ["fusion", "cad", "design for 3d", "tolerance", "clearance", "snap fit", "zatrzask", "thread", "gwint", "hinge", "zawias", "step vs stl", "mesh", "blender", "onshape", "freecad", "build123d", "openscad", "parametric", "print-in-place", "chamfer", "fillet", "enclosure"]),
    ("Materiały i suszenie", ["filament", "pla", "petg", "abs", "asa", "tpu", "nylon", "pa-cf", "carbon fiber", "pla-cf", "petg-cf", "dry", "suszen", "moisture", "wilgoć", "marble", "silk", "matte"]),
    ("Wielokolor / AMS / Wieża / Poop", ["multicolor", "multi-color", "wielokolor", "ams", "flush", "purge", "prime tower", "wipe tower", "poop", "color change", "zmian kolor", "toolchange"]),
    ("Rozwiązywanie problemów / Mechanika", ["stringing", "nitk", "warping", "odklej", "elephant", "stopa słoń", "vfa", "ringing", "ghosting", "banding", "z-wobble", "blob", "zit", "clog", "zatkan", "underextrusion", "overextrusion", "bed adhesion", "pei", "wash", "maintenance", "lubricat", "belt", "paski", "nozzle", "dysza"]),
    ("Post-processing i wykończenie", ["sand", "szlif", "prime", "paint", "vapor", "aceton", "polish", "laser", "insert", "heat set", "wtop", "glue", "klej"]),
]

def extract_video_id(url_or_id: str) -> str:
    s = url_or_id.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    m = re.search(r"(?:watch\?v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", s)
    if not m:
        raise ValueError(f"Cannot extract YouTube video ID from: {url_or_id}")
    return m.group(1)

def detect_yt_dlp() -> str:
    exe = shutil.which("yt-dlp")
    if exe:
        return exe
    for cand in [
        "/usr/local/bin/yt-dlp",
        "/usr/bin/yt-dlp",
    ]:
        if Path(cand).exists():
            return cand
    raise FileNotFoundError("yt-dlp not found")

def classify_video(title: str, description: str, sample_text: str) -> list[str]:
    blob = f"{title}\n{title}\n{description[:1200]}\n{sample_text[:2000]}".lower()
    cats = []
    for cat, kws in CATEGORY_RULES:
        score = sum(1 for kw in kws if kw in blob)
        if score >= 1 and (cat in ("Kobra S1 / Anycubic / ACE Pro", "Post-processing i wykończenie") or score >= 2 or any(kw in title.lower() for kw in kws)):
            cats.append((score, cat))
    cats.sort(reverse=True)
    res = [c for _, c in cats[:3]]
    return res if res else ["Inne / Ogólne 3D"]

def parse_vtt_to_segments(vtt_path: Path) -> list[tuple[str, str]]:
    raw = vtt_path.read_text(encoding="utf-8", errors="ignore")
    segs: list[tuple[str, str]] = []
    cur_ts = "00:00:00"
    seen: set[str] = set()
    buf: list[str] = []
    buf_ts = "00:00:00"
    for line in raw.splitlines():
        line = line.strip()
        m = re.match(r"(\d\d:\d\d:\d\d)\.\d+\s*-->", line)
        if m:
            cur_ts = m.group(1)
            continue
        if not line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        clean = re.sub(r"<[^>]+>", "", line).replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<").replace("&#39;", "'").replace("&quot;", '"').strip()
        if not clean or clean in seen or clean.isdigit():
            continue
        seen.add(clean)
        if not buf:
            buf_ts = cur_ts
        buf.append(clean)
        if sum(len(x) for x in buf) >= 240:
            segs.append((buf_ts, " ".join(buf)))
            buf = []
    if buf:
        segs.append((buf_ts, " ".join(buf)))
    return segs

def parse_txt_to_segments(txt_path: Path) -> list[tuple[str, str]]:
    raw = txt_path.read_text(encoding="utf-8", errors="ignore")
    segs: list[tuple[str, str]] = []
    buf: list[str] = []
    buf_ts = "00:00:00"
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\[(\d\d:\d\d:\d\d)\]\s*(.*)$", line)
        if m:
            ts, text = m.group(1), m.group(2).strip()
        else:
            ts, text = buf_ts, line
        if not text:
            continue
        if not buf:
            buf_ts = ts
        buf.append(text)
        if sum(len(x) for x in buf) >= 240:
            segs.append((buf_ts, " ".join(buf)))
            buf = []
    if buf:
        segs.append((buf_ts, " ".join(buf)))
    return segs

def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY,
            url TEXT,
            title TEXT,
            channel TEXT,
            duration INTEGER,
            upload_date TEXT,
            chapters_json TEXT,
            description TEXT,
            categories_json TEXT,
            summary TEXT,
            lang TEXT,
            transcript_chars INTEGER,
            status TEXT,
            error TEXT,
            updated_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS segments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT,
            ts TEXT,
            text TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_seg_vid ON segments(video_id)")
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS segments_fts USING fts5(
            video_id UNINDEXED,
            title,
            categories,
            ts UNINDEXED,
            text
        )
    """)
    conn.commit()
    return conn

def store_video(conn: sqlite3.Connection, rec: dict, segs: list[tuple[str, str]]) -> None:
    with _db_lock:
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        cats = rec.get("categories") or []
        cats_str = ", ".join(cats)
        conn.execute("""
            INSERT OR REPLACE INTO videos
            (id, url, title, channel, duration, upload_date, chapters_json, description,
             categories_json, summary, lang, transcript_chars, status, error, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            rec["id"], rec["url"], rec.get("title", ""), rec.get("channel", ""),
            int(rec.get("duration") or 0), rec.get("upload_date", ""),
            json.dumps(rec.get("chapters") or [], ensure_ascii=False),
            (rec.get("description") or "")[:4000],
            json.dumps(cats, ensure_ascii=False),
            rec.get("summary", ""),
            rec.get("lang", ""),
            sum(len(t) for _, t in segs),
            rec.get("status", "ok"),
            rec.get("error", ""),
            now,
        ))
        conn.execute("DELETE FROM segments WHERE video_id = ?", (rec["id"],))
        conn.execute("DELETE FROM segments_fts WHERE video_id = ?", (rec["id"],))
        if segs:
            conn.executemany(
                "INSERT INTO segments(video_id, ts, text) VALUES (?, ?, ?)",
                [(rec["id"], ts, tx) for ts, tx in segs],
            )
            conn.executemany(
                "INSERT INTO segments_fts(video_id, title, categories, ts, text) VALUES (?, ?, ?, ?, ?)",
                [(rec["id"], rec.get("title", ""), cats_str, ts, tx) for ts, tx in segs],
            )
        else:
            # Index title + description so metadata-only videos stay searchable too
            meta_txt = f"{rec.get('title','')} — {(rec.get('description') or '')[:1500]}"
            conn.execute(
                "INSERT INTO segments_fts(video_id, title, categories, ts, text) VALUES (?, ?, ?, ?, ?)",
                (rec["id"], rec.get("title", ""), cats_str, "00:00:00", meta_txt),
            )
        conn.commit()

def make_extractive_summary(title: str, chapters: list, segs: list[tuple[str, str]]) -> str:
    parts = []
    if chapters:
        ch_str = "; ".join(f"{int(c.get('start_time',0)//60)}:{int(c.get('start_time',0)%60):02d} {c.get('title','')}" for c in chapters[:12])
        parts.append(f"Rozdziały: {ch_str}")
    if segs:
        key_kws = re.compile(r"\b(best|recommend|tip|always|never|avoid|setting|layer|wall|infill|support|ironing|speed|flow|temp|retract|seam|tolerance|clearance|mm|%|°c|degrees|faster|stronger|smoother|najlep|zawsze|nigdy|ustaw|warstw|ścian|wypełn|podpor|prasow|prędkoś|przepływ)\b", re.I)
        picks = []
        for ts, tx in segs:
            if key_kws.search(tx):
                picks.append(f"[{ts}] {tx[:220]}")
                if len(picks) >= 4:
                    break
        if not picks:
            picks = [f"[{segs[0][0]}] {segs[0][1][:220]}"]
        parts.append(" / ".join(picks))
    return " | ".join(parts)[:1200]

def fetch_one(vid: str, yt_dlp: str, force: bool = False) -> tuple[dict, list[tuple[str, str]]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    url = f"https://www.youtube.com/watch?v={vid}"
    info_path = RAW_DIR / f"{vid}.info.json"
    txt_path = TRANSCRIPTS_DIR / f"{vid}.txt"

    # Seed from prior downloaded Filmy folder if available
    if not info_path.exists() and (PRIOR_DIR / f"{vid}.info.json").exists():
        shutil.copy2(PRIOR_DIR / f"{vid}.info.json", info_path)
    if not txt_path.exists() and (PRIOR_DIR / f"{vid}.txt").exists():
        shutil.copy2(PRIOR_DIR / f"{vid}.txt", txt_path)
    for ext in ("en-orig.vtt", "en.vtt", "pl.vtt"):
        if not (RAW_DIR / f"{vid}.{ext}").exists() and (PRIOR_DIR / f"{vid}.{ext}").exists():
            shutil.copy2(PRIOR_DIR / f"{vid}.{ext}", RAW_DIR / f"{vid}.{ext}")

    need_info = force or not info_path.exists()
    existing_vtts = sorted(RAW_DIR.glob(f"{vid}.*.vtt"))
    need_subs = force or (not txt_path.exists() and not existing_vtts)

    err = ""
    if need_info or need_subs:
        time.sleep(random.uniform(0.15, 0.45))
        cmd = [
            yt_dlp, "--skip-download", "--no-playlist", "--no-warnings",
            "--write-info-json",
            "-o", str(RAW_DIR / "%(id)s.%(ext)s"),
        ]
        if need_subs:
            cmd += ["--write-auto-subs", "--write-subs", "--sub-langs", "en-orig,pl-orig", "--sub-format", "vtt"]
        cmd.append(url)
        for attempt in range(2):
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=75)
            if info_path.exists() and (not need_subs or list(RAW_DIR.glob(f"{vid}.*.vtt"))):
                break
            if "429" in (p.stderr or "") or "Too Many Requests" in (p.stderr or ""):
                err = "http_429_orig"
                time.sleep(3.5 + attempt * 4.0)
                # Retry metadata-only if subs hit 429
                if attempt == 0 and not info_path.exists():
                    cmd_meta = [yt_dlp, "--skip-download", "--no-playlist", "--no-warnings", "--write-info-json", "-o", str(RAW_DIR / "%(id)s.%(ext)s"), url]
                    subprocess.run(cmd_meta, capture_output=True, text=True, timeout=60)
            else:
                if p.stderr:
                    err = p.stderr.strip().splitlines()[-1][:180]
                break

        # Fallback: inspect info.json and try actual original caption track(s) before auto-translated en/pl
        if need_subs and info_path.exists() and not list(RAW_DIR.glob(f"{vid}.*.vtt")) and not txt_path.exists():
            fallback_langs: list[str] = []
            try:
                _info = json.loads(info_path.read_text(encoding="utf-8", errors="ignore"))
                _asubs = _info.get("automatic_captions") or {}
                _subs = _info.get("subtitles") or {}
                _vlang = (_info.get("language") or "").strip()
                if _vlang and f"{_vlang}-orig" in _asubs:
                    fallback_langs.append(f"{_vlang}-orig")
                for _k in sorted(_asubs.keys()):
                    if _k.endswith("-orig") and _k not in fallback_langs:
                        fallback_langs.append(_k)
                if _vlang and _vlang in _subs and _vlang not in fallback_langs:
                    fallback_langs.append(_vlang)
            except Exception:
                pass
            for _k in ("pl-orig", "en-orig", "pl", "en"):
                if _k not in fallback_langs:
                    fallback_langs.append(_k)
            for lang in fallback_langs[:4]:
                p2 = subprocess.run([
                    yt_dlp, "--skip-download", "--no-playlist", "--no-warnings",
                    "--write-auto-subs", "--write-subs", "--sub-langs", lang, "--sub-format", "vtt",
                    "-o", str(RAW_DIR / "%(id)s.%(ext)s"), url
                ], capture_output=True, text=True, timeout=45)
                if list(RAW_DIR.glob(f"{vid}.*.vtt")):
                    err = ""
                    break
                if "429" in (p2.stderr or ""):
                    err = f"http_429_{lang}"
                    time.sleep(2.0)

    info = {}
    if info_path.exists():
        try:
            info = json.loads(info_path.read_text(encoding="utf-8", errors="ignore"))
        except Exception as e:
            err = f"bad_info_json:{e}"

    segs: list[tuple[str, str]] = []
    lang = ""
    def _vtt_rank(p: Path) -> int:
        n = p.name
        if ".en-orig." in n: return 0
        if ".pl-orig." in n: return 1
        if ".en-US-orig." in n: return 2
        if "-orig." in n: return 3
        if ".pl." in n: return 4
        if ".en." in n: return 5
        return 6
    vtts = sorted(RAW_DIR.glob(f"{vid}.*.vtt"), key=_vtt_rank)
    if vtts:
        lang = vtts[0].name.split(".")[-2]
        segs = parse_vtt_to_segments(vtts[0])
        if segs:
            txt_path.write_text("\n".join(f"[{ts}] {tx}" for ts, tx in segs), encoding="utf-8")
    elif txt_path.exists():
        lang = "txt"
        segs = parse_txt_to_segments(txt_path)

    title = info.get("title", vid)
    desc = info.get("description") or ""
    chapters = info.get("chapters") or []
    sample = " ".join(tx for _, tx in segs[:8])
    cats = classify_video(title, desc, sample)
    summary = make_extractive_summary(title, chapters, segs)

    if segs:
        status = "ok"
    elif info:
        status = "meta_only"
    else:
        status = "error"

    return {
        "id": vid,
        "url": url,
        "title": title,
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": int(info.get("duration") or 0),
        "upload_date": info.get("upload_date") or "",
        "chapters": chapters,
        "description": desc,
        "categories": cats,
        "summary": summary,
        "lang": lang,
        "status": status,
        "error": err,
    }, segs

def cmd_ingest_batch(args):
    data = json.loads(Path(args.urls_json).read_text(encoding="utf-8"))
    ids = data["all_ids"] if isinstance(data, dict) else list(data)
    conn = init_db()
    done_ok = {r[0] for r in conn.execute("SELECT id FROM videos WHERE status='ok'").fetchall()}
    if not args.retry_failed:
        todo = [v for v in ids if v not in done_ok]
    else:
        done_meta = set()
        todo = [v for v in ids if v not in done_ok]

    print(f"Total IDs: {len(ids)} | Already ok: {len(done_ok)} | To fetch: {len(todo)} | Workers: {args.workers}")
    if not todo:
        return

    yt_dlp = detect_yt_dlp()
    t0 = time.time()
    counts = Counter()

    def worker(vid):
        rec, segs = fetch_one(vid, yt_dlp, force=args.force)
        store_video(conn, rec, segs)
        return rec["id"], rec["status"], len(segs), rec.get("title", "")[:55], rec.get("error", "")

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(worker, v) for v in todo]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            try:
                vid, st, nseg, ttl, err = fut.result()
                counts[st] += 1
                if idx <= 10 or idx % 15 == 0 or idx == len(todo) or st == "error":
                    with _print_lock:
                        print(f"[{idx:3d}/{len(todo)}] {st:9s} segs={nseg:3d} {vid} | {ttl}" + (f" ({err[:60]})" if err else ""), flush=True)
            except Exception as e:
                counts["exc"] += 1
                with _print_lock:
                    print(f"[{idx:3d}/{len(todo)}] EXC {e}", flush=True)
    dt = time.time() - t0
    print(f"DONE in {dt:.1f}s | {dict(counts)}")

def cmd_add(args):
    vid = extract_video_id(args.url)
    conn = init_db()
    rec, segs = fetch_one(vid, detect_yt_dlp(), force=args.force)
    store_video(conn, rec, segs)
    print(json.dumps({
        "id": rec["id"], "url": rec["url"], "title": rec["title"],
        "channel": rec["channel"], "duration": rec["duration"],
        "categories": rec["categories"], "status": rec["status"],
        "segments": len(segs), "summary": rec["summary"], "error": rec["error"],
    }, ensure_ascii=False, indent=2))

def cmd_search(args):
    conn = init_db()
    q = args.query.strip()
    as_json = bool(getattr(args, "json", False))
    if not q:
        if as_json:
            print(json.dumps({"query": "", "results": []}, ensure_ascii=False, indent=2))
        else:
            print("Empty query")
        return
    # Direct lookup if user passes an 11-char video ID (handles hyphens like z3zt2E-3L90)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", q):
        row = conn.execute("SELECT id, title, channel, duration, categories_json, summary FROM videos WHERE id=?", (q,)).fetchone()
        if row:
            vid, title, ch, dur, cats_j, summ = row
            cats = json.loads(cats_j or "[]")
            if as_json:
                print(json.dumps({
                    "query": q,
                    "results": [{
                        "id": vid, "title": title, "channel": ch, "duration": dur,
                        "categories": cats, "timestamp": "ID", "snippet": (summ or "")[:300],
                    }],
                }, ensure_ascii=False, indent=2))
            else:
                print(f"- [{vid}] {title} ({ch}, {dur//60}:{dur%60:02d}) @ ID")
                print(f"  Kategorie: {', '.join(cats)}")
                print(f"  Fragment:  {summ[:300]}")
            return
    # Split on whitespace and punctuation so '0,28', 'z-offset', 'PLA/PETG' tokenize cleanly for FTS5
    raw_toks = [t for t in re.split(r"[^\w]+", q) if len(t) >= 1]
    fts_q = " ".join(f'"{t}"*' for t in raw_toks if t) if raw_toks else q
    sql = """
        SELECT v.id, v.title, v.channel, v.duration, v.categories_json, f.ts,
               snippet(segments_fts, 4, '[', ']', ' ... ', 24)
        FROM segments_fts f
        JOIN videos v ON v.id = f.video_id
        WHERE segments_fts MATCH ?
    """
    params: list = [fts_q]
    if args.category:
        sql += " AND f.categories LIKE ?"
        params.append(f"%{args.category}%")
    sql += " ORDER BY bm25(segments_fts) LIMIT ?"
    params.append(args.limit)
    rows = conn.execute(sql, params).fetchall()
    if as_json:
        print(json.dumps({
            "query": q,
            "results": [
                {
                    "id": vid, "title": title, "channel": ch, "duration": dur,
                    "categories": json.loads(cats_j or "[]"), "timestamp": ts, "snippet": snip,
                }
                for vid, title, ch, dur, cats_j, ts, snip in rows
            ],
        }, ensure_ascii=False, indent=2))
        return
    if not rows:
        print(f"No hits for: {q}")
        return
    for vid, title, ch, dur, cats_j, ts, snip in rows:
        print(f"- [{vid}] {title} ({ch}, {dur//60}:{dur%60:02d}) @ {ts}")
        print(f"  Kategorie: {', '.join(json.loads(cats_j or '[]'))}")
        print(f"  Fragment:  {snip}")

def cmd_get(args):
    vid = extract_video_id(args.video_id)
    conn = init_db()
    row = conn.execute("SELECT id,url,title,channel,duration,upload_date,chapters_json,description,categories_json,summary,lang,transcript_chars,status FROM videos WHERE id=?", (vid,)).fetchone()
    if not row:
        print("Not found"); return
    print(f"# {row[2]}")
    print(f"URL: {row[1]} | Channel: {row[3]} | Duration: {row[4]//60}:{row[4]%60:02d} | Status: {row[12]} | Lang: {row[10]} | Chars: {row[11]}")
    print(f"Categories: {', '.join(json.loads(row[8] or '[]'))}")
    chs = json.loads(row[6] or "[]")
    if chs:
        print("Chapters:", "; ".join(f"{int(c.get('start_time',0)//60)}:{int(c.get('start_time',0)%60):02d} {c.get('title','')}" for c in chs))
    print(f"Summary: {row[9]}")
    print("\n--- Transcript excerpt ---")
    segs = conn.execute("SELECT ts, text FROM segments WHERE video_id=? ORDER BY id", (vid,)).fetchall()
    used = 0
    for ts, tx in segs:
        line = f"[{ts}] {tx}"
        if used + len(line) > args.max_chars:
            print("... (truncated)")
            break
        print(line)
        used += len(line)

def cmd_stats(args):
    conn = init_db()
    by_status = dict(conn.execute("SELECT status, COUNT(*) FROM videos GROUP BY status").fetchall())
    by_lang = dict(conn.execute("SELECT COALESCE(NULLIF(lang,''),'none'), COUNT(*) FROM videos GROUP BY COALESCE(NULLIF(lang,''),'none') ORDER BY COUNT(*) DESC").fetchall())
    tot_dur = conn.execute("SELECT SUM(duration) FROM videos").fetchone()[0] or 0
    tot_chars = conn.execute("SELECT SUM(transcript_chars) FROM videos").fetchone()[0] or 0
    tot_segs = conn.execute("SELECT COUNT(*) FROM segments").fetchone()[0] or 0
    cats = Counter()
    chs = Counter()
    for (cj, ch) in conn.execute("SELECT categories_json, channel FROM videos").fetchall():
        for c in json.loads(cj or "[]"): cats[c] += 1
        if ch: chs[ch] += 1
    print(f"Videos: {sum(by_status.values())} | Status: {by_status} | Langs: {by_lang}")
    print(f"Total duration: {tot_dur/3600:.1f} h | Transcript chars: {tot_chars:,} | Segments: {tot_segs:,}")
    print("Top categories:")
    for c, n in cats.most_common(12): print(f"  {c:40s}: {n}")
    print("Top channels:")
    for c, n in chs.most_common(12): print(f"  {c:40s}: {n}")

def cmd_export_md(args):
    conn = init_db()
    rows = conn.execute("SELECT id,url,title,channel,duration,categories_json,summary,status,transcript_chars,lang FROM videos ORDER BY title").fetchall()
    by_cat: dict[str, list] = {}
    for r in rows:
        cats = json.loads(r[5] or '["Inne / Ogólne 3D"]')
        by_cat.setdefault(cats[0], []).append(r)

    tot_dur = sum(r[4] or 0 for r in rows)
    tot_ok = sum(1 for r in rows if r[7] == "ok")
    tot_meta = sum(1 for r in rows if r[7] == "meta_only")
    tot_err = sum(1 for r in rows if r[7] == "error")
    tot_chars = sum(r[8] or 0 for r in rows)

    lines = [
        "# Katalog bazy wiedzy wideo 3D / FDM / CAD (`VideoKB`)",
        f"Wygenerowano automatycznie: **{time.strftime('%Y-%m-%d %H:%M')}** | Łącznie filmów: **{len(rows)}** | Transkrypcje `ok`: **{tot_ok}** | Tylko metadane: **{tot_meta}** | Błędy: **{tot_err}** | Łączny czas: **{tot_dur/3600:.1f} godz.** | Tekst transkrypcji: **{tot_chars:,} znaków**",
        "",
        "## Jak korzystać",
        "- **Szukanie w transkrypcjach (FTS5):** `videokb search \"scarf seam\"` albo narzędzie MCP `video_kb_search`.",
        "- **Dodanie dowolnego nowego filmu:** `videokb add \"<URL>\"` albo narzędzie MCP `video_kb_add_url` (automatycznie pobiera metadane, transkrypcję, kategoryzuje i indeksuje!).",
        "- **Podgląd filmu:** `videokb get <VIDEO_ID>`.",
        "",
    ]
    for cat in sorted(by_cat, key=lambda c: -len(by_cat[c])):
        items = by_cat[cat]
        lines.append(f"## {cat} ({len(items)})")
        lines.append("| ID | Tytuł | Kanał | Czas | Status |")
        lines.append("|---|---|---|---:|---|")
        for vid, url, title, ch, dur, _, _, st, tc, lang in items:
            safe_t = (title or vid).replace("|", "/").strip()
            safe_ch = (ch or "").replace("|", "/").strip()
            badge = f"✅ {lang} ({tc//1000}k)" if st == "ok" else ("ℹ️ meta" if st == "meta_only" else "❌ err")
            lines.append(f"| [{vid}]({url}) | {safe_t} | {safe_ch} | {dur//60}:{dur%60:02d} | {badge} |")
        lines.append("")

    out = BASE_DIR / "KATALOG_FILMOW.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Exported {out} ({len(rows)} videos, {len(lines)} lines)")

def main():
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Searchable YouTube Video Knowledge Base (SQLite FTS5)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p1 = sp.add_parser("ingest-batch")
    p1.add_argument("urls_json")
    p1.add_argument("--workers", type=int, default=4)
    p1.add_argument("--retry-failed", action="store_true")
    p1.add_argument("--force", action="store_true")
    p1.set_defaults(func=cmd_ingest_batch)

    p2 = sp.add_parser("add")
    p2.add_argument("url")
    p2.add_argument("--force", action="store_true")
    p2.set_defaults(func=cmd_add)

    p3 = sp.add_parser("search")
    p3.add_argument("query")
    p3.add_argument("--limit", type=int, default=10)
    p3.add_argument("--category", default="")
    p3.add_argument("--json", action="store_true", help="Emit results as JSON")
    p3.set_defaults(func=cmd_search)

    p4 = sp.add_parser("get")
    p4.add_argument("video_id")
    p4.add_argument("--max-chars", type=int, default=6000)
    p4.set_defaults(func=cmd_get)

    p5 = sp.add_parser("stats")
    p5.set_defaults(func=cmd_stats)

    p6 = sp.add_parser("export-md")
    p6.set_defaults(func=cmd_export_md)

    args = ap.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
