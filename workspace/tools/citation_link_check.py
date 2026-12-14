#!/usr/bin/env python3
"""参照リンクの提示チェック（決定論）。

Web検索に基づく調査・報告系の回答で、引用マーカーだけが付いて
「本人が辿れる参照リンク（Markdownリンク）が無い」事故を検出する。

背景: citation_coverage_check.py は引用マーカーを出典として数えるため、
マーカーのみの下書きが通過してしまう。citation_check.py も、引数で渡したURLの
実在と内容照合はするが、下書き本文にそのURLがリンクとして現れるかは
見ていない。本ツールはその「提示」側を担う。

検査内容（全て決定論）:
1. 下書きに引用マーカーがあるのに Markdown リンクが1件も無い -> NG
2. 出典が1件も提示されていない（マーカーもリンクも無い）-> NG
   （本ツールを呼ぶこと自体が「調査・報告系の回答である」宣言になる）
3. --url で渡した出典URLが、下書き内の Markdown リンクのリンク先に
   verbatim で現れない -> そのURLを NG として列挙
4. --url を渡さない場合: Markdown リンクの件数が、引用マーカーの
   出典IDの相異なる件数より少ない -> NG
   （出典のどれか分のリンクが欠けている可能性を件数で検出する近似）
5. Markdown リンクのラベルが空、URLそのもの、またはホスト名だけ -> NG

使い方:
  citation_link_check.py --draft DRAFT [--url URL ...]

exit 0: OK / exit 1: NG

限界:
- マーカーIDとURLの対応そのものは判定しない。それは citation_check.py
  の内容照合と人の目が担う。
- 本ツールを送信前に通す着火は、他の送信前チェックと同型でエージェント
  側に残る。
"""
import argparse
import re
import sys
from urllib.parse import urlparse

MARKER_RE = re.compile("【([^】]*?)†[^】]*】")
LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")


def main():
    ap = argparse.ArgumentParser(description="参照リンクの提示チェック")
    ap.add_argument("--draft", required=True)
    ap.add_argument("--url", action="append", default=[],
                    help="出典URL（citation_check.py に渡したものと同じ集合）。下書き内に Markdown リンクとして現れることを必須とする")
    args = ap.parse_args()

    with open(args.draft, encoding="utf-8") as f:
        text = f.read()

    markers = MARKER_RE.findall(text)
    distinct_marker_ids = sorted(set(markers))
    links = LINK_RE.findall(text)
    link_urls = [u for _, u in links]

    problems = []

    if not markers and not links:
        problems.append("出典の提示が1件も無い（引用マーカーも Markdown リンクも無い）")

    if markers and not links:
        problems.append(
            f"引用マーカーが {len(markers)} 件（出典ID {len(distinct_marker_ids)} 件）あるのに、"
            "辿れる Markdown リンクが1件も無い（マーカーのみは参照リンクとして扱わない）")

    if args.url:
        for url in args.url:
            if url not in link_urls:
                problems.append(f"--url の出典が下書き内にリンクとして現れない: {url}")
    elif markers and links and len(links) < len(distinct_marker_ids):
        problems.append(
            f"Markdown リンクが {len(links)} 件しかないのに引用マーカーの出典IDは "
            f"{len(distinct_marker_ids)} 件ある（出典分のリンクが欠けている疑い）")

    for label, url in links:
        label = label.strip()
        host = urlparse(url).netloc
        if not label:
            problems.append(f"リンクのラベルが空: {url}")
        elif label == url or label == host:
            problems.append(f"リンクのラベルがURL／ホスト名そのもの: [{label}]({url})")

    if problems:
        print(f"NG: 参照リンクの提示に問題が {len(problems)} 件")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"OK: 引用マーカー {len(markers)} 件（出典ID {len(distinct_marker_ids)} 件）／ Markdown リンク {len(links)} 件")
    return 0


if __name__ == "__main__":
    from check_ledger import finish
    sys.exit(finish("citation_link_check", main()))
