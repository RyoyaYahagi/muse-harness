#!/usr/bin/env python3
"""データフロー図の更新候補を差分から機械的に拾うチェック（決定論）。

AGENTS.md の「データフロー図の自動更新」ルールの検知工程を担う。
開発の差分（unified diff）を読んで、構造の節目に当たる可能性のある変更を
カテゴリ別に「候補」として列挙する。候補かどうかを出すだけの道具で、
「構造の節目に当たるか」の判定と作図はエージェントと人の仕事。

使い方:
  dataflow_diff_check.py --diff <diff-file>      # diff ファイルを読む（- で標準入力）
  dataflow_diff_check.py --repo <dir> --range <A..B>   # git diff を実行して読む
  オプション: --json（機械可読で出す）

カテゴリ（ルールの発火条件に対応）:
  - 正: 保存先・スキーマまわり（マイグレーション、CREATE/ALTER TABLE、
        DB ファイル、DB ライブラリの追加）
  - 書き手: 書き込み口・API 面（ルートファイルの追加、POST/PUT/DELETE 等の
        ハンドラ、書き込み系トークン・環境変数）
  - 外部: 外部送信先（追加行に現れる新しい https ホスト）
  - 部品: 部品の追加・削除（ソースファイルの丸ごと削除、新規ディレクトリへの
        新規ファイル、依存パッケージの追加）

候補が1件でもあれば exit 1、無ければ exit 0、入力エラーは exit 2。

限界（機械では判定できないもの）:
- パターンに当たらない構造変更は拾えない（例: 既存ファイル内での保存先の
  切り替えを定数変更だけで行う場合、意味的にだけ書き手が増える場合）
- 逆に、パターンに当たっても構造の節目でない変更も候補に入る（過検出は
  許容する設計。候補の捌きはエージェントが行う）
- URL のホストが「新しい送信先」かどうかは、差分の追加行だけでは
  厳密には分からない（既存コードに元からあるホストも候補に入り得る）
"""
import argparse
import json
import re
import subprocess
import sys
from urllib.parse import urlparse

# ---- ファイルパスに対するパターン: (カテゴリ, 説明, 正規表現) ----
PATH_RULES = [
    ("正", "マイグレーション/スキーマファイル", re.compile(
        r"(^|/)(migrations?|drizzle|prisma)/|schema\.(prisma|sql|ts|js)$|\.sql$", re.I)),
    ("正", "DB ファイル", re.compile(r"\.(sqlite3?|db)$", re.I)),
    ("書き手", "API ルートファイル", re.compile(
        r"(app/api/|pages/api/).*route\.(ts|js|tsx|jsx)$|(^|/)api/.+\.(py|ts|js)$")),
    ("書き手", "環境変数ファイル", re.compile(r"(^|/)\.env(\.|$)", re.I)),
    ("部品", "依存定義ファイル", re.compile(
        r"(^|/)(package\.json|requirements[^/]*\.txt|pyproject\.toml|Cargo\.toml|go\.mod)$")),
]

# ---- 追加行の内容に対するパターン: (カテゴリ, 説明, 正規表現) ----
LINE_RULES = [
    ("正", "DDL（テーブル定義の変更）", re.compile(
        r"\b(CREATE TABLE|ALTER TABLE|DROP TABLE|CREATE INDEX|DROP INDEX)\b", re.I)),
    ("正", "SQLite への接続", re.compile(
        r"\.sqlite3?\b|better-sqlite3|new Database\(|sqlite3\.connect", re.I)),
    ("正", "DB ライブラリの追加", re.compile(
        r'"(better-sqlite3|sqlite3|pg|mysql2|mongoose|prisma|@prisma/client|drizzle-orm|typeorm|sequelize)"\s*:', re.I)),
    ("書き手", "書き込み系 HTTP ハンドラ", re.compile(
        r"export\s+(async\s+)?function\s+(POST|PUT|PATCH|DELETE)\b"
        r"|@(app|router)\.(post|put|patch|delete)\b"
        r"|\.(post|put|patch|delete)\s*\(\s*['\"]/")),
    ("書き手", "書き込み系トークン/秘密の環境変数", re.compile(
        r"\b[A-Z][A-Z0-9_]*(WRITE_TOKEN|API_KEY|SECRET|ACCESS_TOKEN|AUTH_TOKEN)\b")),
    ("部品", "依存パッケージの追加", re.compile(r'^\+\s*"[^"]+"\s*:\s*"[\^~>=<0-9]')),
]

URL_RE = re.compile(r"https?://[^\s'\"\)\]]+")
IGNORED_HOSTS = {"localhost", "127.0.0.1", "example.com", "example.org",
                 "www.w3.org", "schema.org", "fonts.googleapis.com",
                 "fonts.gstatic.com"}

SOURCE_EXT = re.compile(r"\.(ts|tsx|js|jsx|py|rb|go|rs|swift|kt|java|php)$", re.I)
MAX_HITS_PER_FILE_CAT = 3


def parse_diff(text):
    """diff をファイル単位に分解する。各要素: path, is_new, is_deleted, added_lines"""
    files = []
    cur = None
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            if cur:
                files.append(cur)
            cur = {"path": None, "is_new": False, "is_deleted": False, "added": []}
            m = re.search(r" b/(.+)$", raw)
            if m:
                cur["path"] = m.group(1)
        elif cur is not None:
            if raw.startswith("new file mode"):
                cur["is_new"] = True
            elif raw.startswith("deleted file mode"):
                cur["is_deleted"] = True
            elif raw.startswith("+++ b/"):
                cur["path"] = raw[6:]
            elif raw.startswith("+") and not raw.startswith("+++"):
                cur["added"].append(raw[1:])
    if cur:
        files.append(cur)
    return [f for f in files if f["path"]]


def check(files):
    hits = []  # (category, path, description, sample)
    seen = {}
    all_dirs = set()
    for f in files:
        parts = f["path"].split("/")
        if len(parts) > 1:
            all_dirs.add("/".join(parts[:-1]))

    def add(cat, path, desc, sample=""):
        key = (cat, path, desc)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] <= MAX_HITS_PER_FILE_CAT:
            hits.append({"category": cat, "path": path, "rule": desc,
                         "sample": sample.strip()[:120]})

    for f in files:
        path = f["path"]
        for cat, desc, rx in PATH_RULES:
            if rx.search(path):
                if desc == "依存定義ファイル":
                    continue  # 依存は追加行で判定する
                add(cat, path, desc)
        if f["is_deleted"] and SOURCE_EXT.search(path):
            add("部品", path, "ソースファイルの丸ごと削除")
        if f["is_new"] and SOURCE_EXT.search(path):
            d = "/".join(path.split("/")[:-1])
            if d and list(all_dirs).count(d) <= 1 and len(files) > 1:
                # そのディレクトリが差分内でこのファイルだけなら新規領域の可能性
                others = [g for g in files if g is not f
                          and "/".join(g["path"].split("/")[:-1]) == d]
                if not others:
                    add("部品", path, "新規ディレクトリへの新規ファイル（参考）")
        for line in f["added"]:
            if path.endswith("package.json"):
                for cat, desc, rx in LINE_RULES:
                    if desc in ("DB ライブラリの追加", "依存パッケージの追加") and rx.search(line):
                        add(cat, path, desc, line)
                continue
            for cat, desc, rx in LINE_RULES:
                if desc in ("DB ライブラリの追加", "依存パッケージの追加"):
                    continue
                if rx.search(line):
                    sample = line
                    if "トークン" in desc:
                        # 秘密の値そのものは出さない（変数名だけ残す）
                        sample = line.split("=")[0].split(":")[0] + " = ***"
                    add(cat, path, desc, sample)
            for m in URL_RE.finditer(line):
                host = urlparse(m.group(0)).hostname or ""
                if host and host not in IGNORED_HOSTS:
                    add("外部", path, "外部ホストへの参照: " + host, line)
    return hits


def main():
    ap = argparse.ArgumentParser(description="データフロー図の更新候補を差分から拾う")
    ap.add_argument("--diff", help="diff ファイルのパス（- で標準入力）")
    ap.add_argument("--repo", help="git リポジトリのパス（--range と併用）")
    ap.add_argument("--range", help="git のリビジョン範囲（例: main..HEAD）")
    ap.add_argument("--json", action="store_true", help="JSON で出力する")
    args = ap.parse_args()

    if args.diff:
        text = sys.stdin.read() if args.diff == "-" else open(args.diff, encoding="utf-8").read()
    elif args.repo and args.range:
        r = subprocess.run(["git", "-C", args.repo, "diff", args.range],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("git diff に失敗: " + r.stderr.strip()[:300], file=sys.stderr)
            return 2
        text = r.stdout
    else:
        ap.print_usage(sys.stderr)
        print("--diff か --repo/--range のどちらかが必要", file=sys.stderr)
        return 2

    files = parse_diff(text)
    hits = check(files)

    if args.json:
        print(json.dumps({"files": len(files), "candidates": hits},
                         ensure_ascii=False, indent=2))
    else:
        print("対象ファイル: %d 件" % len(files))
        if not hits:
            print("候補なし: 構造の節目に当たる変更は検出されなかった")
        else:
            cats = {}
            for h in hits:
                cats.setdefault(h["category"], []).append(h)
            for cat in ("正", "書き手", "外部", "部品"):
                if cat not in cats:
                    continue
                print("\n[%s] %d 件" % (cat, len(cats[cat])))
                for h in cats[cat]:
                    line = "  - %s : %s" % (h["path"], h["rule"])
                    if h["sample"]:
                        line += " | " + h["sample"]
                    print(line)
            print("\n候補あり: 上記は「構造の節目」の候補。節目に当たるかの判定と、"
                  "当たる場合の図の更新はエージェントが行う（AGENTS.md の図の自動更新ルール）")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
