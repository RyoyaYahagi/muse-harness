#!/usr/bin/env python3
"""英語構造サマリの「構造だけ」チェック（決定論）。

ハイブリッド運用のルール：サマリに入れてよいのは見出し・手順・担当の構造だけ。
制約・数値・モダリティ（指示の強さ）は日本語原文にしか置かない。
このスクリプトはサマリ側に数値とモダリティ表現が混入していないかを機械検査する。

使い方:
  summary_check.py --summary summary.txt

混入が1件でもあれば exit 1。
限界：言い換えられた制約（名詞化された条件など）は検出できない。
最終的な照合は受け手の復唱フェーズ（サマリと原文の食い違い申告）で受ける。
"""
import argparse
import re
import sys
import unicodedata

MODALITY_PATTERNS = [
    # 英語のモダリティ・制約表現
    r"\bmust\b", r"\bshall\b", r"\bshould\b", r"\bmay\b", r"\bmight\b",
    r"\bought to\b", r"\bpreferably\b", r"\bas much as possible\b",
    r"\bas \w+ as possible\b", r"\btry to\b", r"\brequired\b",
    r"\bmandatory\b", r"\bnever\b", r"\balways\b", r"\bonly\b",
    r"\bdo not\b", r"\bdon't\b", r"\bprohibit\w*\b", r"\ballow\w*\b",
    # 日本語のモダリティ・制約表現
    r"なるべく", r"できるだけ", r"してよい", r"しなければならない",
    r"すべき", r"のみ", r"一切", r"禁止", r"許可",
]
NUM_RE = re.compile(r"\d[\d,]*\.?\d*")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", required=True)
    args = ap.parse_args()

    with open(args.summary, encoding="utf-8") as f:
        text = f.read()
    norm = unicodedata.normalize("NFKC", text)

    flagged = []
    for m in NUM_RE.finditer(norm):
        flagged.append(("数値", m.group(0)))
    for pat in MODALITY_PATTERNS:
        for m in re.finditer(pat, norm, flags=re.IGNORECASE):
            flagged.append(("モダリティ/制約", m.group(0)))

    for kind, val in flagged:
        print(f"混入（{kind}）: {val}")
    if flagged:
        print(f"NG: サマリに置いてはいけない要素が {len(flagged)} 件")
        return 1
    print("OK: サマリは構造だけ（数値・モダリティの混入なし）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
