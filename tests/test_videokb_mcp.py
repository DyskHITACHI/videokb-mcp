"""Unit tests for videokb-mcp (ID parsing, categorization, VTT parsing, MCP JSON-RPC protocol)."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from videokb_mcp import cli, server


class VideoKBMcpTests(unittest.TestCase):
    def test_extract_video_id_variants(self):
        self.assertEqual(cli.extract_video_id("dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(cli.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42"), "dQw4w9WgXcQ")
        self.assertEqual(cli.extract_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(cli.extract_video_id("https://youtube.com/shorts/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        with self.assertRaises(ValueError):
            cli.extract_video_id("not-a-youtube-url")

    def test_classify_video_keywords(self):
        cats = cli.classify_video("Anycubic Kobra S1 scarf seam and ironing calibration", "flow rate pressure advance", "")
        self.assertIn("Kobra S1 / Anycubic / ACE Pro", cats)
        self.assertLessEqual(len(cats), 3)

    def test_parse_vtt_deduplicates_lines(self):
        with tempfile.TemporaryDirectory() as td:
            vtt = Path(td) / "sample.en.vtt"
            vtt.write_text(
                "WEBVTT\n\n"
                "00:00:01.000 --> 00:00:03.000\n"
                "Hello world\n\n"
                "00:00:03.000 --> 00:00:05.000\n"
                "Hello world\n"
                "Set slice closing radius to 0.01\n",
                encoding="utf-8",
            )
            segs = cli.parse_vtt_to_segments(vtt)
            self.assertGreaterEqual(len(segs), 1)
            joined = " ".join(t for _, t in segs)
            self.assertIn("slice closing radius", joined)

    def test_mcp_stdio_initialize_and_list_tools(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "ping", "params": {}},
        ]
        stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
        proc = subprocess.run(
            [sys.executable, str(Path(server.__file__))],
            input=stdin_payload,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(len(responses), 3)
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "video-kb")
        tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
        self.assertEqual(tool_names, ["video_kb_search", "video_kb_get_video", "video_kb_add_url", "video_kb_stats"])


if __name__ == "__main__":
    unittest.main()
