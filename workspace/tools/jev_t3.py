#!/usr/bin/env python3
"""Classify a T3 worker report's *meaning* with Jev (trial, 2000-01-01).

The deterministic layer (hooks / bridges / state DB) decides whether a run
reached a terminal state. That layer stays authoritative. This tool only
answers the semantic question the terminal state cannot: does a report that
says "completed" actually mean the work is done, or was it just a receipt,
a premise-audit stop, or a failure after the work itself finished?

Usage:
  python3 jev_t3.py report.txt
  cat report.txt | python3 jev_t3.py

Output (stdout, JSON):
  kind / kind_confidence / is_fully_done (noul) / raw answers
Exit 3 when Jev is unavailable: callers must fall back to reading the
report themselves, never treat "no Jev answer" as "done".
Only send the report text itself; strip anything personal first.
"""
import json
import subprocess
import sys

QUESTIONS = {
    "kind": {
        "type": "choice",
        "instructions": "この報告はどの状態を表しているか？",
        "criteria": {
            "complete": "作業が終わり、成果物と報告が揃っている（本当の完了）",
            "received_only": "材料の受領や待機を表明しただけで、作業はまだ始まっていない",
            "stopped_blocked": "前提の食い違いや障害で止まっており、判断や対応を待っている",
            "failed_partial": "実行は失敗扱いだが、作業の一部または全部は済んでいる",
            "in_progress": "作業の途中経過・進捗の報告である",
        },
    },
    "is_fully_done": {
        "type": "noul",
        "instructions": "この報告は、依頼されたタスクが完全に終了したことを意味するか？",
    },
}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    text = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
    text = text.strip()
    if not text:
        print("empty report text", file=sys.stderr)
        sys.exit(2)
    payload = {"state": text[:6000], "questions": QUESTIONS}
    proc = subprocess.run(
        [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "jev.py")],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True)
    sys.stderr.write(proc.stderr)
    if proc.returncode != 0:
        sys.exit(proc.returncode)
    answers = json.loads(proc.stdout)["answers"]
    kind = answers["kind"]
    out = {
        "kind": kind["choice"],
        "kind_confidence": kind["confidence"],
        "kind_probabilities": kind["probabilities"],
        "is_fully_done": answers["is_fully_done"]["noul"],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
