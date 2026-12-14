#!/usr/bin/env python3
"""T3派遣の再派遣ラッパー（Default-Deny ゲート付き）。

使い方:
  retry_dispatch.py --title T --model M --effort E --file BRIEF \
      --origin CHAT_ID --label LABEL [--max-retries 1] \
      [--rate-limit-wait 300] [--project UUID]

create → watch_wait で待機 → completed なら報告を出して終了。
failed の場合は watch_wait 出力（final report 含む）を失敗分類し、
ゲートを通過した一時障害だけを再派遣する（無条件再派遣はしない）。

分類と判定（Default-Deny）:
  budget_stop     STOP_TRIGGERED / api_turns 上限 / 予算枯渇 → 禁止。
                  同一条件再送を止め、次手を出して終了する。
  rate_limit      429 / rate limit / quota → 待機後1回だけ再派遣。
  env_permission  権限・環境不整合・ツール不在 → 禁止。
  transient_infra Provider error・接続断・SIGKILL/OOM・timeout 等
                  → 最大1回（--max-retries 明示時はその回数まで）。
  unknown         上記に当たらない → 禁止。

試行は1試行1行 JSONL で ~/hooks/state/dispatch-attempts.jsonl へ追記する。
台帳書き込みの失敗では派遣を止めない。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

BRIDGES = os.path.expanduser("~/workspace/tools/bridges/bridges.py")
WATCH = os.path.expanduser("~/workspace/tools/bridges/watch_wait.py")
ACK = os.path.expanduser("~/workspace/tools/bridges/watch_ack.py")
DEFAULT_PROJECT = "00000000-0000-4000-8000-000000000002"
DEFAULT_LEDGER = os.path.expanduser("~/hooks/state/dispatch-attempts.jsonl")

# 分類パターン。優先順位は上から（deny 側を先に見る）:
# budget_stop > env_permission > rate_limit > transient_infra > unknown。
# 複数クラスに当たる出力は、より厳しい側に倒す。
_FAILURE_PATTERNS = [
    ("budget_stop", [
        r"STOP_TRIGGERED",
        r"FAILURE_HANDOFF[^\n]*(?:budget|api_turns|上限|枯渇)",
        r"api[_ ]?turns",
        r"max[_ ]?turns",
        r"turn limit (?:exceeded|reached)",
        r"budget[_ ]?(?:exhausted|stop|limit|exceeded)",
        r"予算(?:枯渇|上限|切れ|超過)",
        r"ターン上限",
    ]),
    ("env_permission", [
        r"permission denied",
        r"access denied",
        r"EACCES",
        r"権限(?:エラー|不足|がない| denied)",
        r"環境不整合",
        r"command not found",
        r"tool[^\n]*(?:not found|unavailable|missing)",
        r"ツール[^\n]*(?:不在|見つから|使えな)",
        r"not installed",
        r"認証(?:失敗|エラー)",
        r"unauthorized",
    ]),
    ("rate_limit", [
        r"\b429\b",
        r"rate[_ ]?limit",
        r"too many requests",
        r"\bquota\b",
        r"レート制限",
    ]),
    ("transient_infra", [
        r"Provider error",
        r"FASTPATH_FAILED",
        r"connection (?:reset|refused|closed|error|dropped)",
        r"ECONNRESET|ECONNREFUSED|ETIMEDOUT",
        r"network error",
        r"接続(?:断|エラー|が切れ)",
        r"SIGKILL",
        r"\bOOM\b|out of memory",
        r"timed? ?out|タイムアウト",
        r"\b50[234]\b|service unavailable|internal server error|bad gateway",
        r"overloaded",
        r"一時障害",
    ]),
]
_COMPILED = [
    (cls, [re.compile(p, re.IGNORECASE) for p in pats])
    for cls, pats in _FAILURE_PATTERNS
]

# 再派遣を禁止するクラスと、その場合の次手。
DENY_NEXT_STEP = {
    "budget_stop": "同一条件での再送は禁止。プロファイルを上げ、"
                   "調査結果を同梱した新規派遣にするか人間/窓口が判断する",
    "env_permission": "環境・権限・ツールの不整合を直してから、"
                      "新規派遣するかどうか人間/窓口が判断する",
    "unknown": "原因を特定してから新規派遣するかどうか人間/窓口が判断する"
               "（自動再派遣はしない）",
}


def classify_failure(text):
    """watch_wait 出力テキストから失敗クラスを返す。未知は unknown。"""
    if not text:
        return "unknown"
    for cls, pats in _COMPILED:
        if any(p.search(text) for p in pats):
            return cls
    return "unknown"


def decide_retry(failure_class, retries_used, max_retries):
    """再派遣ゲート判定。(allowed, reason) を返す。

    retries_used は既に実施した再派遣の総数。transient_infra は
    max_retries（既定1）まで、rate_limit は最大でも1回まで。
    それ以外のクラスは回数によらず禁止（Default-Deny）。
    """
    if failure_class == "transient_infra":
        if retries_used < max_retries:
            return True, "一時障害のため再派遣を許可"
        return False, "一時障害だが再派遣上限に到達"
    if failure_class == "rate_limit":
        if retries_used < min(max_retries, 1):
            return True, "レート制限のため待機後に1回だけ再派遣を許可"
        return False, "レート制限だが再派遣上限（1回）に到達"
    if failure_class in DENY_NEXT_STEP:
        return False, f"{failure_class} は再派遣禁止"
    return False, f"未知の失敗クラス {failure_class!r} は再派遣禁止"


def make_task_id(label, title):
    """label+title から安定した task_id を作る。"""
    digest = hashlib.sha256(f"{label}\0{title}".encode("utf-8")).hexdigest()
    return digest[:16]


def build_record(task_id, attempt, thread_id, started_at, ended_at,
                 status, failure_class, retry_decision, label, model):
    return {
        "task_id": task_id,
        "attempt_id": f"{task_id}:{attempt}",
        "attempt": attempt,
        "thread_id": thread_id,
        "label": label,
        "model": model,
        "started_at": started_at,
        "ended_at": ended_at,
        "status": status,
        "failure_class": failure_class,
        "retry_decision": retry_decision,
    }


def append_ledger(path, record):
    """台帳へ1行追記する。失敗しても例外を出さず False を返す。"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except Exception as e:  # 台帳失敗で派遣を止めない
        print(f"台帳書き込み失敗（派遣は継続）: {e}", file=sys.stderr)
        return False


def _now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def create(args, attempt):
    title = args.title if attempt == 0 else f"{args.title}（再派遣{attempt}）"
    out = run([
        "python3", BRIDGES, "t3", "create",
        "--project", args.project, "--title", title,
        "--instance", "<provider-a>Agent", "--model", args.model,
        "--file", args.file, "--effort", args.effort,
        "--origin", args.origin, "--watch-label", args.label,
    ])
    for line in reversed(out.stdout.strip().splitlines()):
        try:
            return json.loads(line)["thread_id"]
        except Exception:
            continue
    raise RuntimeError(f"create failed: {out.stdout} {out.stderr}")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--title", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--effort", default="high")
    p.add_argument("--file", required=True)
    p.add_argument("--origin", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--max-retries", type=int, default=1)
    p.add_argument("--rate-limit-wait", type=int, default=300,
                   help="rate_limit 時の再派遣前待機秒数（既定300）")
    p.add_argument("--project", default=DEFAULT_PROJECT)
    p.add_argument("--ledger", default=DEFAULT_LEDGER)
    args = p.parse_args(argv)
    if args.max_retries < 0:
        p.error("--max-retries は0以上")

    task_id = make_task_id(args.label, args.title)
    retries_used = 0
    attempt = 0
    while True:
        started_at = _now()
        tid = None
        output = ""
        status = "failed"
        try:
            tid = create(args, attempt)
            print(f"attempt={attempt} thread={tid}", flush=True)
            out = run([
                "python3", WATCH, "--thread", tid,
                "--label", args.label, "--origin", args.origin,
            ])
            output = out.stdout + out.stderr
            print(out.stdout, flush=True)
            m = re.search(r"status=(\w+)", out.stdout)
            status = m.group(1) if m else "failed"
        except Exception as e:
            output = str(e)
            status = "create_failed"
            print(output, flush=True)
        ended_at = _now()

        if status == "completed":
            if tid:
                run(["python3", ACK, "ack", tid, "--ordinal", "1"])
            append_ledger(args.ledger, build_record(
                task_id, attempt, tid, started_at, ended_at,
                status, None, "completed", args.label, args.model))
            print("RETRY_DISPATCH_DONE completed", flush=True)
            return 0

        failure_class = classify_failure(output)
        allowed, reason = decide_retry(
            failure_class, retries_used, args.max_retries)
        if tid:
            run(["python3", ACK, "ack", tid, "--ordinal", "1"])
        append_ledger(args.ledger, build_record(
            task_id, attempt, tid, started_at, ended_at, status,
            failure_class, "retry" if allowed else "deny",
            args.label, args.model))
        print(f"attempt={attempt} status={status} "
              f"failure_class={failure_class} 判定: {reason}", flush=True)

        if not allowed:
            next_step = DENY_NEXT_STEP.get(
                failure_class,
                "再派遣上限に到達。新規派遣するかどうか人間/窓口が判断する")
            print(f"次手: {next_step}", flush=True)
            print(f"RETRY_DISPATCH_DONE failed（再派遣禁止: {failure_class}）",
                  flush=True)
            return 1

        if failure_class == "rate_limit" and args.rate_limit_wait > 0:
            print(f"rate_limit のため {args.rate_limit_wait} 秒待機する",
                  flush=True)
            time.sleep(args.rate_limit_wait)
        retries_used += 1
        attempt += 1
        print(f"再派遣する（{retries_used}/{args.max_retries}）", flush=True)


if __name__ == "__main__":
    sys.exit(main())
