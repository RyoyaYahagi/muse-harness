#!/usr/bin/env python3
"""固有名詞の出典チェック（決定論）。

下書き文から固有名詞（Sudachi の名詞-固有名詞＋英字トークン＋カタカナ連続）を抽出し、
出典テキスト群のどこにも現れないものを「出典なし」として列挙する。
根拠のない固有名詞の混入（例：実在しない製品名・人名を事実として書く）を機械的に止めるための検査。

使い方:
  propernoun_check.py --draft draft.txt --source src1.txt [--source src2.txt ...] [--allow allow.txt]

- allow.txt は1行1語のホワイトリスト（一般語として許すもの）。
- 出典なしが1件でもあれば exit 1、なければ exit 0。
- 漢字の固有名詞は Sudachi の辞書判定に依存する（未知の造語は普通名詞に落ちて素通りし得る＝限界）。
"""
import argparse
import re
import sys
from collections import Counter

from sudachipy import Dictionary, SplitMode

LATIN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]{1,}")
KATAKANA_RE = re.compile(r"[ァ-ヶー]{2,}")


def extract_proper_nouns(text, tokenizer):
    """厳密候補（Sudachi固有名詞＋英字トークン）と、参考候補（カタカナ連続のみ）を分けて返す。"""
    strict = Counter()
    for token in tokenizer.tokenize(text, SplitMode.C):
        pos = token.part_of_speech()
        if pos[0] == "名詞" and pos[1] == "固有名詞":
            strict[token.surface()] += 1
    for m in LATIN_RE.finditer(text):
        strict[m.group(0)] += 1
    soft = Counter()
    for m in KATAKANA_RE.finditer(text):
        if m.group(0) not in strict:
            soft[m.group(0)] += 1
    return strict, soft


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--source", action="append", required=True)
    ap.add_argument("--allow", default=None)
    args = ap.parse_args()

    with open(args.draft, encoding="utf-8") as f:
        draft = f.read()
    sources = ""
    for path in args.source:
        with open(path, encoding="utf-8") as f:
            sources += f.read() + "\n"
    allow = set()
    if args.allow:
        with open(args.allow, encoding="utf-8") as f:
            allow = {line.strip() for line in f if line.strip()}

    tokenizer = Dictionary().tokenizer()
    strict, soft = extract_proper_nouns(draft, tokenizer)
    sources_lower = sources.lower()

    def has_source(noun):
        return noun in allow or noun in sources or noun.lower() in sources_lower

    flagged = [(n, c) for n, c in sorted(strict.items()) if not has_source(n)]
    warned = [(n, c) for n, c in sorted(soft.items()) if not has_source(n)]

    for noun, count in flagged:
        print(f"出典なし: {noun}（下書き内に{count}回）")
    for noun, count in warned:
        print(f"参考（カタカナ連続・一般名詞の可能性あり）: {noun}（下書き内に{count}回）")
    if flagged:
        print(f"NG: 出典のない固有名詞が {len(flagged)} 件")
        return 1
    print("OK: 固有名詞は全て出典に存在する")
    return 0


if __name__ == "__main__":
    from check_ledger import finish
    sys.exit(finish("propernoun_check", main()))
