#!/usr/bin/env python3
"""数値・日付の出典チェック（決定論）。

下書き文から数値（金額・割合・件数・倍率など）と日付を抽出し、
出典テキストに同じ値（表記ゆれを正規化した上で）が存在しないものを列挙する。
出典にない数字を事実として書く事故を機械的に止めるための検査。

使い方:
  numeric_check.py --draft draft.txt --source src1.txt [--source src2.txt ...] [--allow allow.txt]

正規化:
- 全角数字→半角、カンマ区切り除去、空白除去
- 日付は YYYY-MM-DD / YYYY年M月D日 / M月D日 / YYYY/MM/DD を ISO 形式に寄せて照合
- 数値は小数・負号・%付きも対象。単独の小さな整数（1〜9）は一般の序数・個数でも頻出するため対象外（--strict で含める）
- パーセントと割合の相互変換（例：50% と 0.5）は照合しない＝出典側に同じ表記が要る（安全側）
- 照合は絶対値で行う（-18.0% の節約を「18%減」と書くような符号の付け替えは許す）。符号の意味的な正しさは人間が文脈で確認すること

出典なしが1件でもあれば exit 1。
限界：言い換えられた数値表現（「約3倍」「半分」など漢字・概数表現）は抽出できない。
"""
import argparse
import re
import sys
import unicodedata

NUM_RE = re.compile(r"-?\d[\d,]*\.?\d*\s*(?:%|％|円|件|人|回|倍|時間|分|秒|日|月|年|トークン|字|pt|ポイント)?")
DATE_PATTERNS = [
    re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})"),
    re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日"),
    re.compile(r"(\d{1,2})月(\d{1,2})日"),
]


def normalize(text):
    text = unicodedata.normalize("NFKC", text)
    return text.replace(",", "").replace(" ", "").replace("　", "")


def extract_dates(text):
    dates = set()
    for pat in DATE_PATTERNS:
        for m in pat.finditer(text):
            parts = [int(g) for g in m.groups()]
            if len(parts) == 3:
                y, mo, d = parts
                dates.add(f"{y:04d}-{mo:02d}-{d:02d}")
            else:
                mo, d = parts
                dates.add(f"????-{mo:02d}-{d:02d}")
    return dates


def source_dates(text):
    """出典側の日付は年あり・年なし両方の形で持つ（下書きの年省略と照合できるように）。"""
    dates = set()
    for pat in DATE_PATTERNS:
        for m in pat.finditer(text):
            parts = [int(g) for g in m.groups()]
            if len(parts) == 3:
                y, mo, d = parts
                dates.add(f"{y:04d}-{mo:02d}-{d:02d}")
                dates.add(f"????-{mo:02d}-{d:02d}")
            else:
                mo, d = parts
                dates.add(f"????-{mo:02d}-{d:02d}")
    return dates


def extract_numbers(text, strict=False):
    """日付に含まれる数値を二重に数えないよう、日付マッチ範囲を除外してから抽出する。"""
    masked = list(text)
    for pat in DATE_PATTERNS:
        for m in pat.finditer(text):
            for i in range(m.start(), m.end()):
                masked[i] = " "
    rest = "".join(masked)
    nums = {}
    for m in NUM_RE.finditer(rest):
        raw = m.group(0)
        val = raw.rstrip()
        core = re.match(r"-?\d+\.?\d*", val.replace(",", ""))
        if not core:
            continue
        num = core.group(0)
        try:
            f = float(num)
        except ValueError:
            continue
        if not strict and -10 < f < 10 and f == int(f) and "." not in num:
            continue  # 小さな整数は対象外
        nums.setdefault(num, []).append(raw)
    return nums


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--source", action="append", required=True)
    ap.add_argument("--allow", default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    with open(args.draft, encoding="utf-8") as f:
        draft_raw = f.read()
    sources_raw = ""
    for path in args.source:
        with open(path, encoding="utf-8") as f:
            sources_raw += f.read() + "\n"
    allow = set()
    if args.allow:
        with open(args.allow, encoding="utf-8") as f:
            allow = {normalize(line.strip()) for line in f if line.strip()}

    draft = normalize(draft_raw)
    sources = normalize(sources_raw)
    src_dates = source_dates(sources_raw)

    flagged = []

    for d in sorted(extract_dates(draft_raw)):
        if d not in src_dates and d not in allow:
            flagged.append(("日付", d))

    src_vals = {abs(float(k)) for k in extract_numbers(sources, strict=True).keys()}
    for num, raws in sorted(extract_numbers(draft, strict=args.strict).items()):
        if abs(float(num)) in src_vals or num in allow:
            continue
        flagged.append(("数値", f"{num}（例：{raws[0]}）"))

    for kind, val in flagged:
        print(f"出典なし{name_suffix(kind)}: {val}")
    if flagged:
        print(f"NG: 出典のない数値・日付が {len(flagged)} 件")
        return 1
    print("OK: 数値・日付は全て出典に存在する")
    return 0


def name_suffix(kind):
    return f"（{kind}）"


if __name__ == "__main__":
    from check_ledger import finish
    sys.exit(finish("numeric_check", main()))
