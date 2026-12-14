#!/usr/bin/env python3
"""出典リンクの実在確認＋内容照合（決定論）。

Web検索に基づく回答の下書きと、その出典URL群を受け取り、
1. 各URLへ実際にアクセスし、到達可否・HTTPステータス・リダイレクト先（最終URL）を記録する
2. 取得したページ本文を出典テキストとして保存する
3. 既存の numeric_check.py / propernoun_check.py をその出典で実行し、
   下書き中の数値・日付・固有名詞が出典のどこにも無いものを NG として列挙する

使い方:
  citation_check.py --draft draft.txt --url URL [--url URL ...] [--allow allow.txt] [--strict] [--keep-dir DIR]
  citation_check.py --draft draft.txt --url URL --local URL 保存済み本文ファイル
    （全文保存した出典は --local で渡すと再取得せず、そのファイルを出典として照合する。
     リンクの実在は元の取得時点で確認済みの扱いにする）

終了コード: 到達できないURLが1件でもある、または出典なしの数値・固有名詞が
1件でもあれば exit 1。全部問題なければ exit 0。

限界:
- 判定するのは「出典に同じ値・名前が実在するか」まで。文の意味レベルの一致
  （言い換え・解釈のずれ・文脈の取り違え）は判定しない。
- JSで描画されるページは本文が取れず、照合が当てにならないことがある。
  その場合は本文の取得字数を警告として出す。
- 取得は通常のGETのみ。ログイン必須・bot遮断のページは到達不可として正直に報告する。
"""
import argparse
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path

LEDGER = Path("citation-check-ledger.jsonl")
JST = timezone(timedelta(hours=9))

TOOLS_DIR = Path(__file__).resolve().parent
NUMERIC_CHECK = TOOLS_DIR / "numeric_check.py"
PROPERNOUN_CHECK = TOOLS_DIR / "propernoun_check.py"
VENV_PYTHON = TOOLS_DIR / ".venv" / "bin" / "python"
UA = "citation-check/1.0"
TIMEOUT = 20
SHORT_BODY_CHARS = 200


class TextExtractor(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
        if tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth == 0:
            self.parts.append(data)


def fetch(url):
    """(ok, status, final_url, text, error) を返す。"""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            status = resp.status
            final_url = resp.geturl()
            ctype = resp.headers.get_content_type()
            charset = resp.headers.get_content_charset() or "utf-8"
            raw = resp.read()
    except urllib.error.HTTPError as e:
        return False, e.code, url, "", f"HTTP {e.code} {e.reason}"
    except Exception as e:
        return False, None, url, "", f"{type(e).__name__}: {e}"
    try:
        decoded = raw.decode(charset, errors="replace")
    except LookupError:
        decoded = raw.decode("utf-8", errors="replace")
    if ctype == "text/html":
        parser = TextExtractor()
        parser.feed(decoded)
        text = "".join(parser.parts)
        lines = [ln.strip() for ln in text.splitlines()]
        text = "\n".join(ln for ln in lines if ln)
    else:
        text = decoded
    return True, status, final_url, text, ""


def run_check(cmd, draft, sources, allow, extra):
    args = cmd + ["--draft", str(draft)]
    for s in sources:
        args += ["--source", str(s)]
    if allow:
        args += ["--allow", str(allow)]
    args += extra
    proc = subprocess.run(args, capture_output=True, text=True)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--url", action="append", required=True)
    ap.add_argument("--local", action="append", nargs=2, metavar=("URL", "PATH"), default=[],
                    help="取得済みの出典本文ファイル。対応するURLは再取得せずこのファイルで照合する（複数指定可）")
    ap.add_argument("--allow", default=None)
    ap.add_argument("--strict", action="store_true", help="numeric_check に --strict を渡す")
    ap.add_argument("--keep-dir", default=None, help="取得した出典テキストを残すディレクトリ")
    args = ap.parse_args()

    draft = Path(args.draft)
    if not draft.exists():
        print(f"NG: 下書きファイルが無い: {draft}")
        return 1

    if args.keep_dir:
        out_dir = Path(args.keep_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        cleanup = None
    else:
        cleanup = tempfile.TemporaryDirectory(prefix="citation-check-")
        out_dir = Path(cleanup.name)

    print("== 出典リンクの実在確認 ==")
    local_map = {u: p for u, p in args.local}
    sources = []
    failed = 0
    reused = 0
    for i, url in enumerate(args.url, 1):
        if url in local_map:
            lp = Path(local_map[url])
            if lp.is_file():
                # 保存済みの全文を再利用し、二重フェッチを避ける。
                # リンクの実在は元の取得時点で確認済みの扱いとし、ここでは再取得しない
                text = lp.read_text(encoding="utf-8", errors="replace")
                src_path = out_dir / f"source-{i}.txt"
                src_path.write_text(text, encoding="utf-8")
                sources.append(src_path)
                reused += 1
                print(f"OK 取得済み本文を再利用: {url} (本文 {len(text)} 字, {lp})")
                if len(text) < SHORT_BODY_CHARS:
                    print(f"  警告: 本文が {len(text)} 字しかない。この出典の照合結果は当てにならない")
                continue
            print(f"警告: --local のファイルが無いため通常取得する: {lp}")
        ok, status, final_url, text, err = fetch(url)
        if not ok:
            failed += 1
            print(f"NG 到達不可: {url} ({err})")
            continue
        src_path = out_dir / f"source-{i}.txt"
        src_path.write_text(text, encoding="utf-8")
        sources.append(src_path)
        note = f"OK 到達: {url} (HTTP {status}, 本文 {len(text)} 字"
        if final_url != url:
            note += f", リダイレクト先: {final_url}"
        note += ")"
        print(note)
        if len(text) < SHORT_BODY_CHARS:
            print(f"  警告: 本文が {len(text)} 字しか取れていない。JS描画等で本文が取得できていない可能性があり、この出典の照合結果は当てにならない")

    if not sources:
        print("NG: 到達できた出典が1件も無いため照合できない")
        return 1

    extra = ["--strict"] if args.strict else []
    print("\n== 数値・日付の出典照合 (numeric_check) ==")
    rc_num, out_num = run_check([sys.executable, str(NUMERIC_CHECK)], draft, sources, args.allow, extra)
    print(out_num if out_num else "(出力なし)")

    print("\n== 固有名詞の出典照合 (propernoun_check) ==")
    noun_python = str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable
    rc_noun, out_noun = run_check([noun_python, str(PROPERNOUN_CHECK)], draft, sources, args.allow, [])
    print(out_noun if out_noun else "(出力なし)")

    problems = failed + (1 if rc_num != 0 else 0) + (1 if rc_noun != 0 else 0)
    print("\n== まとめ ==")
    print(f"到達不可のURL: {failed} 件 / 数値チェック: {'NG' if rc_num != 0 else 'OK'} / 固有名詞チェック: {'NG' if rc_noun != 0 else 'OK'}")
    if args.keep_dir:
        print(f"出典テキストの保存先: {out_dir}")
    record = {
        "ts": datetime.now(JST).isoformat(timespec="seconds"),
        "draft": str(draft),
        "urls": args.url,
        "local_reused": reused,
        "unreachable": failed,
        "numeric": "NG" if rc_num != 0 else "OK",
        "propernoun": "NG" if rc_noun != 0 else "OK",
        "result": "NG" if problems else "OK",
    }
    try:
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with LEDGER.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"証跡ログに記録した: {LEDGER}")
    except Exception as e:
        print(f"警告: 証跡ログへの記録に失敗した: {e}", file=sys.stderr)
    if cleanup:
        cleanup.cleanup()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
