#!/usr/bin/env python3
"""Thin client for the TypeSafe Jev decision model (System One API).

Jev is a decision model, not a text model: it takes a `state` plus typed
questions (noul = yes/no, choice = pick one, score = ordered rubric) and
returns probabilities. Use it only for bounded judgments that can be
expressed in those three shapes. It never replaces retrieval, deterministic
code, or the main agent's final decision.

Usage:
  echo '{"state": "...", "questions": {"q": {"type": "noul",
        "instructions": "..."}}}' | python3 jev.py
  python3 jev.py request.json
  python3 jev.py --selftest

Behaviour:
  - Default route is the TypeSafe official API
    (https://api.typesafe.ai/v1/systemone), model jev-1.13.0, priced per
    input token. Auth uses the registered `custom.host-typesafe` connection:
    this process only ever handles a credential surrogate, which Muse
    swaps for the real key on egress to api.typesafe.ai.
  - If the official route reports the model gone or the credential
    rejected (401/403/404/410), exit 3 and let the caller continue
    without Jev. Never silently switch routes or models.
  - Transient failures (connection drops, timeouts, broken response
    JSON, HTTP 429/5xx) are retried up to 3 times with 1s/3s/8s
    backoff; if they do not recover, exit 3 with a one-line warning
    instead of a traceback, so callers can treat it as "Jev
    unavailable" uniformly.
  - Keep `state` minimal and free of personal identifiers: Jev is an
    external service.
  - Stdout is the raw JSON response only; timing goes to stderr.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.environ.get("DYNAMIC_CREDENTIALS_BIN", "<connector-setup-bin>"))
try:
    from dynamic_credentials import (
        DynamicCredentialError, add_surrogate_to_request)
except Exception:  # published copy: no surrogate helper
    import types as _types
    _stub = _types.ModuleType('dynamic_credentials')
    class DynamicCredentialError(Exception):
        pass
    def add_surrogate_to_request(req, name, allowed_hosts=None):
        raise DynamicCredentialError(
            "dynamic_credentials unavailable")
    _stub.DynamicCredentialError = DynamicCredentialError
    _stub.add_surrogate_to_request = add_surrogate_to_request
    sys.modules.setdefault('dynamic_credentials', _stub)

OFFICIAL_ENDPOINT = "https://api.typesafe.ai/v1/systemone"
OFFICIAL_MODEL = "jev-1.13.0"
CREDENTIAL_NAME = "custom.host-typesafe"
ALLOWED_HOSTS = ["api.typesafe.ai"]
TIMEOUT = 30
MAX_ATTEMPTS = 4
RETRY_WAITS = (1, 3, 8)
UNAVAILABLE_CODES = (401, 403, 404, 410)
RETRYABLE_CODES = (429, 500, 502, 503, 504, 529)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # 認証つきリクエストのリダイレクト追随は、資格情報の送り先が
    # 登録ホストから外れる経路になり得るため、追随せず HTTPError
    # として呼び出し側の通常のエラー処理に落とす
    def redirect_request(self, *args):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


def _route():
    return OFFICIAL_ENDPOINT, OFFICIAL_MODEL, "official"


def _build_request(endpoint, body, route):
    headers = {"Content-Type": "application/json",
               "User-Agent": "muse-harness-jev/1.0"}
    req = urllib.request.Request(endpoint, data=body, method="POST",
                                 headers=headers)
    add_surrogate_to_request(req, CREDENTIAL_NAME,
                             allowed_hosts=ALLOWED_HOSTS)
    return req


def call(payload):
    endpoint, model, route = _route()
    payload.setdefault("model", model)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    started = time.time()
    last_failure = "unknown"
    for attempt in range(MAX_ATTEMPTS):
        try:
            req = _build_request(endpoint, body, route)
        except DynamicCredentialError as e:
            # surrogate が取れないのは接続基盤側の問題で、HTTP を
            # 撃ち直しても直らない。呼び出し側のリトライに委ねるため、
            # ここでは利用不可として即座に返す。例外の文面には資格情報
            # 由来の文字列が混ざり得るので、型名だけを出す
            print(f"jev unavailable (credential error: {type(e).__name__})",
                  file=sys.stderr)
            sys.exit(3)
        try:
            with _OPENER.open(req, timeout=TIMEOUT) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            if e.code in UNAVAILABLE_CODES:
                elapsed = time.time() - started
                print(f"jev unavailable (HTTP {e.code}, {elapsed:.1f}s): {detail}",
                      file=sys.stderr)
                sys.exit(3)
            if e.code not in RETRYABLE_CODES:
                elapsed = time.time() - started
                print(f"jev error (HTTP {e.code}, {elapsed:.1f}s): {detail}",
                      file=sys.stderr)
                sys.exit(1)
            last_failure = f"HTTP {e.code}: {detail}"
        except (urllib.error.URLError, ConnectionError, TimeoutError,
                ValueError) as e:
            # 接続断・タイムアウト・応答 JSON の破損は、呼び出し側にとって
            # 「一時的に Jev が使えない」でしかない。traceback で落とすと
            # バッチ全体が止まるため、HTTP の一時的失敗と同じ扱いに寄せる
            last_failure = f"{type(e).__name__}: {e}"
        else:
            elapsed = time.time() - started
            usage = result.get("usage") or {}
            print(f"jev ok: {elapsed:.1f}s cost={usage.get('cost')} "
                  f"in={usage.get('input_tokens')} out={usage.get('output_tokens')}",
                  file=sys.stderr)
            return result
        if attempt < MAX_ATTEMPTS - 1:
            time.sleep(RETRY_WAITS[attempt])
    elapsed = time.time() - started
    print(f"jev unavailable after {MAX_ATTEMPTS} attempts ({elapsed:.1f}s): "
          f"{last_failure}", file=sys.stderr)
    sys.exit(3)


def main():
    if "--selftest" in sys.argv:
        payload = {
            "state": "A user message says: please remind me tomorrow.",
            "questions": {
                "is_reminder": {
                    "type": "noul",
                    "instructions": "Is this a request to create a reminder?",
                },
                "route": {
                    "type": "choice",
                    "instructions": "Which handling route fits best?",
                    "criteria": {
                        "remind": "Create a reminder",
                        "answer": "Answer a question directly",
                        "other": "Something else",
                    },
                },
            },
        }
    else:
        args = [a for a in sys.argv[1:] if not a.startswith("--")]
        raw = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
        payload = json.loads(raw)
    print(json.dumps(call(payload), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
