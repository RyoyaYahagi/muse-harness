#!/usr/bin/env python3
"""文単位の出典カバレッジ検査。

下書きを文に割り、出典（Markdownリンク / 素のURL / 引用マーカー）
を含まない文を列挙する。「事実を述べた文には文ごとに出典を付ける」
（出典提示ルール）のうち、機械で数えられる部分だけを担う。

- 文に「出典不要」が含まれていれば免除する（自分で実測した事実など、
  Web出典が原理的に付かない事実を文中で明示するためのマーカー）。
- --allow FILE: 1行1件の部分文字列。含む文は免除する。
- 短い文（12字未満）は相づち・接続の断片として対象外。
- 意味の判定はしない。列挙された文が「出典の要る事実文か、見立てか、
  実測か」の切り分けはエージェントの判断として残る。

exit 0: 出典なし文なし / exit 1: 出典なし文あり
"""
import argparse
import re
import sys

CITATION_MARKER_RE = "【[^】]*†[^】]*】"
LINK_RE = re.compile(r"\]\(https?://|https?://|" + CITATION_MARKER_RE)
EXEMPT_MARKER = "出典不要"
MIN_LEN = 12


def strip_links(s):
    """リンク記法を取り除いた残りの本文を返す。"""
    s = re.sub(r"\[[^\]]*\]\(https?://[^)]*\)", "", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub("【[^】]*†[^】]*】", "", s)
    return s.strip()


def split_sentences(text):
    """(行番号, 文) のリストを返す。改行と句読点で割る。

    文末の直後に置かれたリンクだけの断片は、前の文に付属するものとして
    結合する（「…形。[タイトル](URL)」の書き方を文の出典として扱う）。
    """
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^(#{1,6}\s+|[-*・]\s+|\d+\.\s+)", "", line)
        parts = [p.strip() for p in re.split(r"(?<=[。！？])", line) if p.strip()]
        merged = []
        for p in parts:
            if merged and LINK_RE.search(p) and len(strip_links(p)) < MIN_LEN:
                merged[-1] += p
            else:
                merged.append(p)
        for p in merged:
            out.append((lineno, p))
    return out


def main():
    ap = argparse.ArgumentParser(description="文単位の出典カバレッジ検査")
    ap.add_argument("--draft", required=True)
    ap.add_argument("--allow", help="免除する部分文字列を1行1件で書いたファイル")
    args = ap.parse_args()

    allow = []
    if args.allow:
        with open(args.allow, encoding="utf-8") as f:
            allow = [l.strip() for l in f if l.strip()]

    with open(args.draft, encoding="utf-8") as f:
        text = f.read()

    uncovered = []
    for lineno, sent in split_sentences(text):
        if len(sent) < MIN_LEN:
            continue
        if LINK_RE.search(sent):
            continue
        if EXEMPT_MARKER in sent:
            continue
        if any(a in sent for a in allow):
            continue
        uncovered.append((lineno, sent))

    if uncovered:
        print(f"出典なし文: {len(uncovered)} 件")
        for lineno, sent in uncovered:
            print(f"  L{lineno}: {sent}")
        print("各文について「Web出典を付ける／実測と明示する／見立てと明示する／出典不要と書く」のいずれかを済ませてから送ること。")
        return 1
    print("OK: 出典なし文なし")
    return 0


if __name__ == "__main__":
    from check_ledger import finish
    sys.exit(finish("citation_coverage_check", main()))
