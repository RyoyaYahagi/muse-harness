#!/usr/bin/env python3
"""長期メモリ文書の見出し別サイズを決定論的に集計する。

出力するのは見出し名・バイト数・行番号だけであり、本文は転記しない。
前回比は履歴 JSONL（見出し名とバイト数のみ）の直前レコードと比較する。
使い方:
  python3 memory_size_report.py \
      [--memory MEMORY.md] \
      [--history memory-size-history.jsonl] \
      [--output memory-size-report-YYYY-MM-DD.md] \
      [--top 10] [--no-record]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HEADING_RE = re.compile(r"^(#{1,2})\s+(.*?)\s*$")
LONG_LINE_THRESHOLDS = (1000, 2000, 4000)
PREAMBLE_NAME = "(冒頭)"


def parse_sections(raw: bytes) -> tuple[list[dict], list[dict]]:
    """レベル1-2見出し単位で区切る。レベル1は冒頭扱いとし、レベル2で区切る。"""
    lines = raw.splitlines(keepends=True)
    sections: list[dict] = []
    current = {"heading": PREAMBLE_NAME, "level": 0, "start_line": 1,
               "bytes": 0, "lines": 0, "long": {t: [0, 0] for t in LONG_LINE_THRESHOLDS}}
    line_records: list[dict] = []
    for idx, line in enumerate(lines, start=1):
        text = line.decode("utf-8", errors="replace").rstrip("\r\n")
        m = HEADING_RE.match(text)
        if m and len(m.group(1)) == 2:
            sections.append(current)
            current = {"heading": m.group(2), "level": 2, "start_line": idx,
                       "bytes": 0, "lines": 0,
                       "long": {t: [0, 0] for t in LONG_LINE_THRESHOLDS}}
        nbytes = len(line)
        current["bytes"] += nbytes
        current["lines"] += 1
        for t in LONG_LINE_THRESHOLDS:
            if nbytes >= t:
                current["long"][t][0] += 1
                current["long"][t][1] += nbytes
        line_records.append({"line": idx, "section": current["heading"],
                             "bytes": nbytes, "chars": len(text)})
    sections.append(current)
    # 先頭の空の冒頭（ファイルが ## で始まる場合）は落とす
    if sections and sections[0]["heading"] == PREAMBLE_NAME and sections[0]["bytes"] == 0:
        sections.pop(0)
    return sections, line_records


def load_previous(history: Path) -> dict | None:
    if not history.exists():
        return None
    last = None
    for line in history.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            last = json.loads(line)
        except json.JSONDecodeError:
            continue
    return last


def fmt_delta(cur: int, prev: int | None) -> str:
    if prev is None:
        return "前回記録なし"
    d = cur - prev
    return f"{d:+,} B"


def build_report(memory: Path, sections: list[dict], line_records: list[dict],
                 previous: dict | None, top: int, now: datetime) -> str:
    total_bytes = sum(s["bytes"] for s in sections)
    total_lines = sum(s["lines"] for s in sections)
    prev_sections = {}
    prev_total = None
    prev_stamp = None
    if previous:
        prev_sections = {s["heading"]: s["bytes"] for s in previous.get("sections", [])}
        prev_total = previous.get("total_bytes")
        prev_stamp = previous.get("timestamp")
    out: list[str] = []
    out.append("---")
    out.append("type: report")
    out.append("title: MEMORY.md 見出し別サイズ集計")
    out.append("description: 見出し名とバイト数のみの決定論集計（本文転記なし）")
    out.append("tags: [memory-audit, size-report]")
    out.append(f"timestamp: {now.isoformat()}")
    out.append("---")
    out.append("")
    out.append("# MEMORY.md 見出し別サイズ集計")
    out.append("")
    out.append(f"- 対象: `{memory}`")
    out.append(f"- 集計日時: {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    out.append(f"- 総量: {total_bytes:,} B / {total_lines:,} 行（前回比: {fmt_delta(total_bytes, prev_total)}"
               + (f"、前回記録: {prev_stamp}" if prev_stamp else "") + "）")
    out.append("- 区切り: レベル2見出し単位（レベル1と冒頭文は「(冒頭)」）。バイト数は改行を含む。")
    out.append("")
    out.append("## 見出し別バイト数")
    out.append("")
    out.append("| 見出し | 開始行 | 行数 | バイト数 | 割合 | 前回比 |")
    out.append("|---|---:|---:|---:|---:|---:|")
    for s in sections:
        share = (s["bytes"] / total_bytes * 100) if total_bytes else 0.0
        out.append(f"| {s['heading']} | {s['start_line']:,} | {s['lines']:,} | "
                   f"{s['bytes']:,} | {share:.1f}% | {fmt_delta(s['bytes'], prev_sections.get(s['heading']))} |")
    out.append("")
    out.append("## 長大行の分布（見出し別）")
    out.append("")
    header = "| 見出し | " + " | ".join(f"{t:,}B以上の行（件数 / 合計B）" for t in LONG_LINE_THRESHOLDS) + " |"
    out.append(header)
    out.append("|---|" + "---:|" * len(LONG_LINE_THRESHOLDS))
    for s in sections:
        cells = " | ".join(f"{s['long'][t][0]:,} / {s['long'][t][1]:,}" for t in LONG_LINE_THRESHOLDS)
        out.append(f"| {s['heading']} | {cells} |")
    out.append("")
    out.append(f"## 長大行トップ{top}（行番号とバイト数のみ）")
    out.append("")
    out.append("| 順位 | 行番号 | 見出し | バイト数 | 文字数 |")
    out.append("|---:|---:|---|---:|---:|")
    longest = sorted(line_records, key=lambda r: (-r["bytes"], r["line"]))[:top]
    for rank, r in enumerate(longest, start=1):
        out.append(f"| {rank} | {r['line']:,} | {r['section']} | {r['bytes']:,} | {r['chars']:,} |")
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--memory", type=Path, default=Path("MEMORY.md"))
    ap.add_argument("--history", type=Path,
                    default=Path("memory-size-history.jsonl"))
    ap.add_argument("--output", type=Path, default=None, help="Markdownレポートの保存先（省略時は標準出力のみ）")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--no-record", action="store_true", help="履歴へ追記しない")
    args = ap.parse_args(argv)

    if not args.memory.exists():
        print(f"対象ファイルが無い: {args.memory}", file=sys.stderr)
        return 1
    raw = args.memory.read_bytes()
    sections, line_records = parse_sections(raw)
    previous = load_previous(args.history)
    now = datetime.now(ZoneInfo("Asia/Tokyo"))
    report = build_report(args.memory, sections, line_records, previous, args.top, now)
    print(report)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report + "\n", encoding="utf-8")
    if not args.no_record:
        args.history.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": now.isoformat(),
            "total_bytes": sum(s["bytes"] for s in sections),
            "total_lines": sum(s["lines"] for s in sections),
            "sections": [{"heading": s["heading"], "bytes": s["bytes"], "lines": s["lines"]}
                         for s in sections],
        }
        with args.history.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
