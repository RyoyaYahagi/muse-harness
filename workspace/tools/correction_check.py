#!/usr/bin/env python3
"""訂正テーブルの旧誤認語チェック（決定論・助言段）。

入力テキストに、訂正テーブル（corrections.md）の「旧誤認語」が含まれて
いたら warn を出す。訂正済みの古い誤解を成果物やブリーフに
再混入させる事故を機械的に止めるための検査。

使い方:
  correction_check.py <file> [<file> ...] [--table corrections.md]

- 検知対象は旧誤認語だけ。正しい事実側の語は対象にしない。
- warn があっても終了コードは常に 0（助言段。送信を止めるのは窓口の判断）。
- テーブルが読めない・列が見つからない場合は stderr に明示して exit 0
  （黙って素通りしたことにしないため）。
"""
import argparse
import os
import re
import sys

DEFAULT_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corrections.md")
CODE_SPAN_RE = re.compile(r"`([^`]+)`")


def load_old_terms(table_path):
    """訂正テーブルの「旧誤認語」列から、バッククォート内の検知語を集める。"""
    with open(table_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    header_idx = None
    term_col = None
    entity_col = 0
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip().strip("|").split("|")]
        if "旧誤認語" in cells:
            header_idx = i
            term_col = cells.index("旧誤認語")
            if "対象（実体）" in cells:
                entity_col = cells.index("対象（実体）")
            break
    if header_idx is None:
        raise ValueError("訂正テーブルに「旧誤認語」列の見出し行が見つからない")
    terms = []  # (検知語, 対象)
    for line in lines[header_idx + 1:]:
        if not line.strip().startswith("|"):
            if terms:
                break
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) <= term_col or set(cells[term_col]) <= set("-: "):
            continue
        entity = cells[entity_col] if len(cells) > entity_col else ""
        for term in CODE_SPAN_RE.findall(cells[term_col]):
            terms.append((term, entity))
    return terms


def main():
    parser = argparse.ArgumentParser(description="訂正テーブルの旧誤認語チェック")
    parser.add_argument("files", nargs="+", help="検査対象のテキストファイル")
    parser.add_argument("--table", default=DEFAULT_TABLE, help="訂正テーブルのパス")
    args = parser.parse_args()

    try:
        terms = load_old_terms(args.table)
    except (OSError, ValueError) as exc:
        print(f"WARN: 訂正テーブルを読めないため照合を省略した: {exc}", file=sys.stderr)
        return 0
    if not terms:
        print("WARN: 訂正テーブルに検知語が0件のため照合を省略した", file=sys.stderr)
        return 0

    hits = 0
    for path in args.files:
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            print(f"WARN: 対象ファイルを読めない: {path}: {exc}", file=sys.stderr)
            continue
        for term, entity in terms:
            for m in re.finditer(re.escape(term), text):
                line_no = text.count("\n", 0, m.start()) + 1
                print(f"WARN: {path}:{line_no}: 旧誤認語「{term}」を検出（対象: {entity}）。"
                      f"訂正テーブル {args.table} の正しい事実を確認すること")
                hits += 1
    if hits:
        print(f"correction_check: 旧誤認語 {hits} 件を検出（助言段のため終了コードは 0）")
    else:
        print("correction_check: 旧誤認語の混入なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
