#!/usr/bin/env python3
"""AI Slop UI チェック（決定論、warn段）。

池田泰延 @clockmaker『AIで失敗しがちなHTMLコーディング』の
問題1〜15のうち、文字列パターンで拾えるものを機械検出する。
正本のルール集はスキル ai-slop-ui。

使い方:
  ai_slop_ui_check.py <file...> [--warn-only]

- 対象は HTML / CSS / JS / TS などのテキストファイル（拡張子は問わない）
- 各指摘は「ファイル:行 [問題N/ルールID] メッセージ」で出す
- 指摘が1件でもあれば exit 1（--warn-only では exit 0）
- 意図がある指摘は、スキル側の運用どおり理由を残して通してよい。
  このチェックを通すこと自体を目的にしない

限界（機械では検出できないもの）:
- ポエム調かどうか、情報の重複、数値演出に意味があるか、定番デザインの
  セット判定（半透明カード等）は意味の判断が要り、人のレビューで受ける
- CSSネストの可読性、aria が「過剰」かどうかの線引き（件数は目安だけ出す）
- 画像やレンダリング結果そのものの見た目（目視3点はスキル手順で別途行う）
"""
import argparse
import re
import sys

PURPLE_HEX = (
    "667eea|764ba2|8b5cf6|a855f7|7c3aed|9333ea|6d28d9|7e22ce|"
    "6366f1|818cf8|4f46e5|4338ca"
)

RULES = [
    # (id, problem, pattern, message)
    ("purple-gradient", "問題2",
     re.compile(r"(linear-gradient|conic-gradient|radial-gradient)[^;}{]*"
                r"(purple|violet|#(?:" + PURPLE_HEX + r"))", re.I),
     "定番の紫グラデーションの疑い。目的から決めた色でないなら使わない"),
    ("rgba-comma", "問題8",
     re.compile(r"rgba\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*,"),
     "rgba() のカンマ区切り旧構文。rgb(0 0 0 / 50%) 形式の新構文で書く"),
    ("media-old-syntax", "問題10",
     re.compile(r"@media[^{]*\((?:max|min)-width\s*:"),
     "メディアクエリの旧記法。レンジ構文 (width <= 600px) を優先し、1pxずらしの隙間を作らない"),
    ("precise-number", "問題12",
     re.compile(r"\b\d+\.\d{3,}\b\s*(?:s|ms|px|em|rem)?\b|\bscale\(\s*\d+\.\d{2,}\s*\)"),
     "意味のない細かすぎる数値の疑い（0.31s / scale(1.078) 型）。体感に差がなければ丸める"),
    ("precise-number", "問題12",
     re.compile(r"\b\d+\.\d{2,}s\b"),
     "意味のない細かすぎる数値の疑い（0.31s 型）。体感に差がなければ丸める（0.3s 等）"),
    ("dialog-div", "問題13",
     re.compile(r"role\s*=\s*[\"']dialog[\"']"),
     "div への role=dialog によるモーダル自作の疑い。<dialog> と command/commandfor を使う"),
    ("resizeobserver-guard", "問題15",
     re.compile(r"[\"']ResizeObserver[\"']\s+in\s+window|typeof\s+ResizeObserver"),
     "ResizeObserver の余計な存在分岐。主要ブラウザ対応済みのため直接使う"),
    ("css-supports-overguard", "問題15",
     re.compile(r"typeof\s+CSS\s*!==\s*[\"']undefined[\"']"),
     "CSS.supports への過剰ガード。CSS.supports(...) だけでよい"),
    ("scroll-listener", "問題11",
     re.compile(r"addEventListener\(\s*[\"']scroll[\"']"),
     "scroll リスナの自作の疑い。進捗バー等は CSS の animation-timeline: scroll() で書けないか確認する"),
    ("letter-spacing-wide", "問題4",
     re.compile(r"letter-spacing\s*:\s*(0\.(?:[2-9]|\d{2,})|[1-9]\d*(?:\.\d+)?)\s*em"),
     "letter-spacing が広すぎる疑い。日本語に欧文の文字組みを当てない"),
    ("emoji-decoration", "問題2付随",
     re.compile(r"[\U0001F300-\U0001FAFF☀-➿]"),
     "絵文字の混入。装飾目的の絵文字・乱発でないか確認する"),
]

ARIA_THRESHOLD = 10


def check_text(text):
    hits = []
    lines = text.splitlines()
    aria_count = 0
    for i, line in enumerate(lines, 1):
        seen = set()
        for rid, problem, pat, msg in RULES:
            if rid in seen:
                continue
            m = pat.search(line)
            if m:
                seen.add(rid)
                hits.append((i, problem, rid, msg, line.strip()[:80]))
        aria_count += line.count("aria-")
    if aria_count > ARIA_THRESHOLD:
        hits.append((0, "問題14", "aria-excess",
                     f"aria-* の出現が {aria_count} 件と多い。標準タグで足りる所は標準タグで整理する"
                     "（No ARIA is better than Bad ARIA）", ""))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--warn-only", action="store_true", help="指摘があっても exit 0")
    args = ap.parse_args()
    total = 0
    for path in args.files:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        for line, problem, rid, msg, excerpt in check_text(text):
            loc = f"{path}:{line}" if line else path
            print(f"WARN {loc} [{problem}/{rid}] {msg}")
            if excerpt:
                print(f"     {excerpt}")
            total += 1
    if total:
        print(f"ai_slop_ui_check: {total} 件の指摘（warn）")
        print("限界: ポエム度・情報の重複・定番セット判定は機械では検出できない。スキル ai-slop-ui の目視と判断で受けること")
        return 0 if args.warn_only else 1
    print("OK: AI Slop パターンの機械検出なし")
    return 0


if __name__ == "__main__":
    try:
        from check_ledger import finish
        sys.exit(finish("ai_slop_ui_check", main()))
    except ImportError:
        sys.exit(main())
