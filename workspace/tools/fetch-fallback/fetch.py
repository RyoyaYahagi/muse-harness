#!/usr/bin/env python3
"""Fetch a public URL's text (read-only GET).

Honest identification: requests carry a plain tool User-Agent.
TLS verification is always on. There is no alternate-egress
fallback and no attempt to work around access restrictions:
if the site refuses the request, the fetch fails and says so.

Usage: fetch.py <url> [--max-chars N]
Output: a META header line (route, http status, ssl mode, bytes)
followed by extracted plain text (HTML stripped; PDF text via
pdftotext when available).
Read-only: GET only, no cookies, no form posts.
"""
import html.parser
import os
import re
import subprocess
import sys
import tempfile

UA = "muse-harness-fetch/1.0"


class Stripper(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        if tag in ("p", "br", "div", "tr", "li", "h1", "h2", "h3", "h4"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def strip_html(text):
    s = Stripper()
    try:
        s.feed(text)
    except Exception:
        pass
    body = "".join(s.parts)
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n", body)
    return body.strip()


def extract(path, is_pdf):
    if is_pdf:
        try:
            out = subprocess.run(["pdftotext", "-layout", path, "-"],
                                 capture_output=True, text=True, timeout=60)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout
        except Exception:
            pass
        return ""
    raw = open(path, "rb").read()
    text = None
    for enc in ("utf-8", "shift_jis", "euc_jp"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    return strip_html(text)


def try_primary(url):
    fd, path = tempfile.mkstemp(suffix=".bin")
    os.close(fd)
    try:
        r = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", "25", "-A", UA,
             "-o", path, "-w", "%{http_code} %{content_type}", url],
            capture_output=True, text=True, timeout=35)
        meta = (r.stdout or "").split()
        code = int(meta[0]) if meta and meta[0].isdigit() else 0
        ctype = meta[1] if len(meta) > 1 else ""
        size = os.path.getsize(path)
        if code == 200 and size > 0:
            is_pdf = "pdf" in ctype or url.lower().endswith(".pdf")
            text = extract(path, is_pdf)
            if text:
                return ("primary", code, "verified", size, text)
        return None
    except Exception:
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def main():
    args = sys.argv[1:]
    if not args:
        print("usage: fetch.py <url> [--max-chars N]", file=sys.stderr)
        sys.exit(2)
    url = args[0]
    max_chars = 20000
    if "--max-chars" in args:
        max_chars = int(args[args.index("--max-chars") + 1])
    got = try_primary(url)
    if got is None:
        print(f"META route=failed url={url}")
        print("FETCH_FAILED")
        sys.exit(1)
    route, code, ssl_mode, size, text = got
    print(f"META route={route} http={code} ssl={ssl_mode} "
          f"bytes={size} url={url}")
    print(text[:max_chars])


if __name__ == "__main__":
    main()
