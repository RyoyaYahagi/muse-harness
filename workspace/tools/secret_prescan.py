#!/usr/bin/env python3
"""機密チェックの前段機械スキャン（決定論・読み取り専用）。

成果物の機密チェックを2段化するための前段。資格情報らしき箇所を
機械的に洗い出し、後段（<strong-model> 等の意味判定）が見る範囲を「引っかかった
箇所と差分」だけに絞るのが目的。

使い方:
  secret_prescan.py <file-or-dir> [<file-or-dir> ...] [--json]

- 対象ファイルは変更しない。ネットワークアクセスなし。
- 出力に資格情報の実値は出さない（該当値はマスクし、前後の抜粋だけ出す）。
- 終了コード: 検出あり=1、なし=0、エラー=2。
- バイナリらしいファイル（NUL を含む／UTF-8 で読めない）は走査対象外として
  数だけ報告する。
"""
import argparse
import json
import os
import re
import sys

# --- 検出パターン（値そのものを捕捉するものは group "value" を持つ） ---
PATTERNS = [
    ("private_key_block",
     re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    ("aws_access_key_id",
     re.compile(r"\b(?P<value>AKIA[0-9A-Z]{16})\b")),
    ("github_token",
     re.compile(r"\b(?P<value>(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("api_key_sk_prefix",
     re.compile(r"\b(?P<value>sk-[A-Za-z0-9_-]{16,})\b")),
    ("slack_token",
     re.compile(r"\b(?P<value>xox[baprs]-[A-Za-z0-9-]{10,})\b")),
    ("google_api_key",
     re.compile(r"\b(?P<value>AIza[0-9A-Za-z_-]{20,})\b")),
]

ASSIGN_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])(api[_-]?key|access[_-]?token|auth[_-]?token|"
    r"client[_-]?secret|secret|password|passwd|private[_-]?key)"
    r"(?![A-Za-z0-9])\s*[:=]\s*"
    r"[\"']?(?P<value>[^\s\"',}\]]{8,})"
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PASS_HINT_RE = re.compile(r"(?i)(pass(word)?|pwd)\s*[:=]\s*[\"']?(?P<value>[^\s\"',]{4,})")

# プレースホルダ・参照とみなして除外する値の特徴
PLACEHOLDER_MARKERS = (
    "example", "xxx", "your_", "your-", "placeholder", "dummy", "sample",
    "changeme", "change-me", "change_me", "redacted", "<", ">", "${", "$(",
    "os.environ", "process.env", "getenv", "env[", "vault", "secret://",
    "***", "...", "todo", "fixme",
)
PLACEHOLDER_EXACT = {"null", "none", "true", "false", "undefined", "********"}


def is_placeholder(value):
    v = value.strip().strip("\"'")
    low = v.lower()
    if low in PLACEHOLDER_EXACT:
        return True
    if any(m in low for m in PLACEHOLDER_MARKERS):
        return True
    # 同一文字の繰り返しだけの値（---- や ==== 等）は値らしい形ではない
    if len(set(v)) <= 1:
        return True
    return False


def mask(value):
    """実値を出さないためのマスク。先頭2字だけ残し長さを示す。"""
    if len(value) <= 4:
        return "****"
    return "%s****(%d chars)" % (value[:2], len(value))


def make_excerpt(line, start, end, value=None):
    """該当箇所の前後抜粋。値が分かっている場合は行内の出現を全てマスクする。"""
    text = line.rstrip("\n")
    if value:
        text = text.replace(value, mask(value))
        # マスク後の位置は概算でよい（表示用）
        start = max(0, start - 0)
    lo = max(0, start - 30)
    hi = min(len(text), end + 30)
    excerpt = text[lo:hi].strip()
    if lo > 0:
        excerpt = "..." + excerpt
    if hi < len(text):
        excerpt = excerpt + "..."
    return excerpt


def scan_line(line, lineno, path, findings):
    for name, rx in PATTERNS:
        for m in rx.finditer(line):
            value = m.groupdict().get("value")
            findings.append({
                "file": path, "line": lineno, "pattern": name,
                "excerpt": make_excerpt(line, m.start(), m.end(), value),
            })
    m = ASSIGN_RE.search(line)
    if m and not is_placeholder(m.group("value")):
        findings.append({
            "file": path, "line": lineno, "pattern": "credential_assignment",
            "excerpt": make_excerpt(line, m.start("value"), m.end("value"),
                                    m.group("value")),
        })
    # メールアドレスとパスワードらしい代入が同じ行にある組み合わせ
    if EMAIL_RE.search(line):
        pm = PASS_HINT_RE.search(line)
        if pm and not is_placeholder(pm.group("value")):
            findings.append({
                "file": path, "line": lineno,
                "pattern": "email_password_combo",
                "excerpt": make_excerpt(line, pm.start("value"),
                                        pm.end("value"), pm.group("value")),
            })


def scan_file(path, findings, stats):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as e:
        print("WARN: 読めないファイルを飛ばす: %s (%s)" % (path, e), file=sys.stderr)
        stats["skipped"] += 1
        return
    if b"\x00" in raw[:8192]:
        stats["skipped"] += 1
        return
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        stats["skipped"] += 1
        return
    stats["scanned"] += 1
    for i, line in enumerate(text.splitlines(), 1):
        scan_line(line, i, path, findings)


def collect_files(paths):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
        elif os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d != ".git"]
                for n in sorted(names):
                    files.append(os.path.join(root, n))
        else:
            print("ERROR: 存在しないパス: %s" % p, file=sys.stderr)
            return None
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description="機密チェックの前段機械スキャン")
    ap.add_argument("paths", nargs="+", help="ファイルまたはディレクトリ（再帰）")
    ap.add_argument("--json", action="store_true", help="機械可読 JSON で出す")
    args = ap.parse_args(argv)

    files = collect_files(args.paths)
    if files is None:
        return 2
    findings = []
    stats = {"scanned": 0, "skipped": 0}
    for f in files:
        scan_file(f, findings, stats)

    if args.json:
        print(json.dumps({
            "findings": findings,
            "scanned_files": stats["scanned"],
            "skipped_files": stats["skipped"],
        }, ensure_ascii=False, indent=1))
    else:
        for f in findings:
            print("%s:%d: [%s] %s" % (f["file"], f["line"], f["pattern"],
                                      f["excerpt"]))
        print("--- scanned=%d skipped=%d findings=%d"
              % (stats["scanned"], stats["skipped"], len(findings)),
              file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
