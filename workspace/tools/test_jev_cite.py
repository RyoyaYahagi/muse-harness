#!/usr/bin/env python3
"""jev_cite.py の接続耐性テスト。

Jev 側の瞬断は実サービス相手では再現できないため、jev.py をスタブに
差し替えて「失敗→復旧」「常時失敗」「矛盾判定」の3形を検証する。
スタブの差し替えは環境変数 JEV_CITE_JEV_PATH、対象スクリプトの差し替えは
JEV_CITE_SCRIPT（旧実装との比較用）で行う。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SCRIPT = os.environ.get("JEV_CITE_SCRIPT", str(TOOLS / "jev_cite.py"))

PAIR = {"id": "t1", "claim": "投資額は32億円である",
        "source": "株式会社テスト重工の新工場への投資額は32億円、従業員数は240人である。"}

FLAKY_STUB = '''
import json, os, sys
from pathlib import Path
p = Path(os.environ["STUB_STATE"])
n = int(p.read_text()) if p.exists() else 0
p.write_text(str(n + 1))
if n < 2:
    print("Traceback (most recent call last):", file=sys.stderr)
    print("http.client.RemoteDisconnected: stub failure", file=sys.stderr)
    sys.exit(1)
print(json.dumps({"answers": {"verdict": {
    "choice": "supports", "confidence": 0.42,
    "probabilities": {"supports": 0.42, "contradicts": 0.3, "no_mention": 0.28}}}}))
'''

DEAD_STUB = '''
import sys
print("Traceback (most recent call last):", file=sys.stderr)
print("http.client.RemoteDisconnected: stub always down", file=sys.stderr)
sys.exit(1)
'''

CONTRA_STUB = '''
import json
print(json.dumps({"answers": {"verdict": {
    "choice": "contradicts", "confidence": 0.9,
    "probabilities": {"supports": 0.05, "contradicts": 0.9, "no_mention": 0.05}}}}))
'''


def run_cite(stub_source, pairs):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        stub_path = td / "jev_stub.py"
        stub_path.write_text(stub_source, encoding="utf-8")
        pairs_path = td / "pairs.jsonl"
        pairs_path.write_text(
            "\n".join(json.dumps(p, ensure_ascii=False) for p in pairs) + "\n",
            encoding="utf-8")
        env = dict(os.environ)
        env["JEV_CITE_JEV_PATH"] = str(stub_path)
        env["STUB_STATE"] = str(td / "count")
        env["HOME"] = str(td)
        return subprocess.run(
            [sys.executable, SCRIPT, str(pairs_path)],
            capture_output=True, text=True, env=env, timeout=120)


def result_rows(proc):
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


class TestJevCiteResilience(unittest.TestCase):
    def test_flaky_recovers_and_completes(self):
        proc = run_cite(FLAKY_STUB, [PAIR])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = result_rows(proc)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verdict"], "supports")
        self.assertEqual(rows[0]["confidence"], 0.42)

    def test_dead_stub_unavailable_exit3_no_traceback(self):
        proc = run_cite(DEAD_STUB, [PAIR])
        self.assertEqual(proc.returncode, 3, proc.stderr)
        rows = result_rows(proc)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verdict"], "unavailable")
        self.assertNotIn("Traceback", proc.stderr)

    def test_contradicts_exit1(self):
        proc = run_cite(CONTRA_STUB, [PAIR])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        rows = result_rows(proc)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verdict"], "contradicts")


if __name__ == "__main__":
    unittest.main()
