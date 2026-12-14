#!/usr/bin/env python3
"""Semantic citation double-check with Jev (manual tool, adopted 2000-01-01).

The mechanical citation checks (citation_check.py etc.) verify that a
link exists and that proper nouns / numbers in a claim appear in the
source text. They do NOT verify that the source actually supports the
claim's meaning. This tool is the second pair of eyes for that layer:
for each claim/source-excerpt pair it asks Jev whether the source
supports the claim, contradicts it, or says nothing about it.

Intended use: large sourced reports only, run by the window agent
before sending. Feed it the claims that carry citations together with
the excerpt of each source that is supposed to support them. Review
by hand every pair that comes back contradicts / no_mention, plus
low-confidence ones. NEVER auto-edit a draft from Jev's verdict alone.

Usage:
  python3 jev_cite.py pairs.jsonl
  cat pairs.jsonl | python3 jev_cite.py

Input: JSON Lines, one object per line:
  {"claim": "...", "source": "...", "id": "optional label"}
Output: JSON Lines on stdout, one result per input line:
  {"id": ..., "verdict": "supports|contradicts|no_mention|unavailable",
   "confidence": ..., "probabilities": {...}}
A pair whose Jev calls keep failing is reported as "unavailable"
instead of aborting the batch. A summary count goes to stderr.
Exit 1 when any pair contradicts or is not mentioned, else exit 3
when any pair is unavailable (the report then ships with the
mechanical checks only, and the sender should say the semantic
check was skipped), else exit 0.
Keep sources to public material or the user's own text; do not send
personal data (mail bodies, private records) to this external route.
"""
import json
import os
import subprocess
import sys
import time

QUESTION = {
    "type": "choice",
    "instructions": "出典テキストは、主張を支えているか？",
    "criteria": {
        "supports": "出典テキストが主張の内容を述べている、または主張を裏付ける事実を述べている",
        "contradicts": "出典テキストが主張と反対の内容、または主張と両立しない事実を述べている",
        "no_mention": "出典テキストは主張の内容について述べていない、または主張との関係が薄い",
    },
}


# テストでスタブへ差し替えられるよう、jev.py のパスは環境変数で上書きできる
JEV_PATH = os.environ.get(
    "JEV_CITE_JEV_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "jev.py"))
RETRY_WAITS = (2, 5)


def _call_jev(payload):
    """Jev を1回呼ぶ。verdict が取り出せなければ None（呼び出し側で再試行する）。"""
    try:
        proc = subprocess.run(
            [sys.executable, JEV_PATH],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True, text=True)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    try:
        ans = json.loads(proc.stdout)["answers"]["verdict"]
        return {"verdict": ans["choice"], "confidence": ans["confidence"],
                "probabilities": ans["probabilities"]}
    except (ValueError, KeyError, TypeError):
        return None


def check_one(item):
    claim = (item.get("claim") or "").strip()
    source = (item.get("source") or "").strip()
    if not claim or not source:
        return {"id": item.get("id"), "verdict": "invalid_input",
                "confidence": None, "probabilities": {}}
    state = "出典テキスト:\n" + source[:6000] + "\n\n主張:\n" + claim[:1000]
    payload = {"state": state, "questions": {"verdict": QUESTION}}
    # Jev 側の瞬断（2000-01-01 実測）でバッチ全体を落とさないため、失敗は
    # ペア単位で再試行し、復旧しないペアは unavailable として申告形に落とす
    for attempt in range(len(RETRY_WAITS) + 1):
        result = _call_jev(payload)
        if result is not None:
            return {"id": item.get("id"), **result}
        if attempt < len(RETRY_WAITS):
            time.sleep(RETRY_WAITS[attempt])
    print(f"警告: Jev 呼び出しが復旧せず未判定（id={item.get('id')}）",
          file=sys.stderr)
    return {"id": item.get("id"), "verdict": "unavailable",
            "confidence": None, "probabilities": {}}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raw = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
    items = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not items:
        print("no pairs in input", file=sys.stderr)
        return None
    counts = {}
    for item in items:
        result = check_one(item)
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        print(json.dumps(result, ensure_ascii=False))
    print("summary: " + json.dumps(counts, ensure_ascii=False),
          file=sys.stderr)
    return counts


if __name__ == "__main__":
    _input = next((a for a in sys.argv[1:] if not a.startswith("--")), None)

    def _record(code):
        try:
            from check_ledger import finish
            # exit 3 は所見ありの失敗ではなく意味チェックの省略なので、
            # 台帳では ng でなく skipped として区別する
            if code == 3:
                finish("jev_cite", code, draft=_input, to_stderr=True,
                       result="skipped")
            else:
                finish("jev_cite", code, draft=_input, to_stderr=True)
        except Exception as e:
            print(f"警告: 証跡台帳への記録に失敗（{e}）", file=sys.stderr)

    try:
        _counts = main()
    except SystemExit as e:
        _record(e.code if isinstance(e.code, int) else 1)
        raise
    if _counts is None:
        _record(2)
        sys.exit(2)
    _findings = _counts.get("contradicts", 0) + _counts.get("no_mention", 0)
    if _findings:
        _code = 1
    elif _counts.get("unavailable", 0):
        _code = 3
    else:
        _code = 0
    _record(_code)
    sys.exit(_code)
