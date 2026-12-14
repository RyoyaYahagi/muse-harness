#!/usr/bin/env python3
# ARCHIVED / DO NOT RUN (2000-01-01): VM-side GitHub connector use was discontinued.
# Use the Host poller + CI bridge (`bridges.py ci status`) / Host gh instead.
# This file is kept only as the historical implementation.
"""ci_wait.py — GitHub Checks の完了を機械的に待つ。

使い方:
  python3 ci_wait.py <owner> <repo> <pr-number> [--interval 120] [--timeout 2700]

pull_request_read の get_check_runs（Checks API）をポーリングし、対象 PR の
全チェックが completed になったら、名前・結論・所要時間の一覧を表示して
exit 0（全 success）/ exit 3（failure 等を含む）で終わる。
タイムアウトは exit 2。レビューや判定の委譲は、これが終わってから出す。

同じ PR に対する二重起動はロックで防ぐ（起動済みなら exit 4）。
完了時は結果を verify_record.py の台帳へ自動で記録する（head 単位）。

ロックは CI 結果が確定した正常完了時だけ自分で消す。例外・タイムアウトで
終わった場合は失敗マーカーを追記してロックを残す：sweep フック
（pipeline-watch-sweep）が「ロック残り＋PID 死亡」を異常終了の証拠として
検知して窓口を起こすため（2000-01-01 変更。変更前は try/finally で例外時も
ロックが消え、PR の ci_wait の例外死を sweep が検知できなかった）。
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

STATE_DIR = os.path.expanduser("~/hooks/state")
VERIFY_RECORD = os.path.expanduser("~/workspace/tools/bridges/verify_record.py")


def check_runs(owner, repo, pr):
    args = json.dumps({"method": "get_check_runs", "owner": owner,
                       "repo": repo, "pullNumber": pr})
    # 一過性の空応答・壊れた応答で待ち全体を落とさないよう再試行する
    # （2000-01-01、PR の main 取り込み直後に空応答で1回落ちた実績で
    # 3回再試行を入れたが、2000-01-01 に PR で3回とも JSON でない応答が
    # 返り待ちが落ちた。承認カードのタイムアウト等で数分単位の不調があり
    # 得るため、8回・最大約5分まで粘り、失敗時は生応答の先頭をログに残す）。
    last = None
    for attempt in range(8):
        out = ""
        try:
            out = subprocess.run(
                [os.environ.get("GITHUB_CLI_BIN", "github"), "call-tool", "--name", "pull_request_read",
                 "--arguments-json", args],
                capture_output=True, text=True, timeout=180).stdout
            d = json.loads(out[out.find("{"):])
            return json.loads(d["result"]["content"][0]["text"]).get("check_runs", [])
        except Exception as e:
            last = e
            print(f"check_runs attempt {attempt + 1}/8 failed: {e!r} "
                  f"raw_head={out[:200]!r}", file=sys.stderr, flush=True)
            if attempt < 7:
                time.sleep(min(15 * (attempt + 1), 60))
    raise last


def parse(ts):
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def acquire_lock(owner, repo, pr):
    """同じ PR の ci_wait が既に走っていたら None を返す（呼び出し側は exit 4）。"""
    path = os.path.join(STATE_DIR, f"ci-wait-{owner}-{repo}-{pr}.lock")
    if os.path.exists(path):
        try:
            pid = int(open(path).read().split()[0])
            os.kill(pid, 0)
            return None  # 前任が生存中
        except (ValueError, IndexError, ProcessLookupError, PermissionError):
            pass  # 死んだ前任のロックは奪う
    with open(path, "w") as f:
        f.write(f"{os.getpid()} {datetime.now(timezone.utc).isoformat()}\n")
    return path


def pr_head(owner, repo, pr):
    """PR の現在の head SHA を、承認不要の call-read-tool で取得する。"""
    args = json.dumps({"owner": owner, "repo": repo, "state": "open"})
    out = subprocess.run(
        [os.environ.get("GITHUB_CLI_BIN", "github"), "call-read-tool", "--name",
         "list_pull_requests", "--arguments-json", args],
        capture_output=True, text=True, timeout=60).stdout
    d = json.loads(out[out.find("{"):])
    arr = json.loads(d["result"]["content"][0]["text"])
    for p in arr:
        if p.get("number") == pr:
            return (p.get("head") or {}).get("sha")
    return None


def record_result(owner, repo, pr, runs, bad):
    head = next((r.get("head_sha") for r in runs if r.get("head_sha")), None)
    if not head:
        try:
            head = pr_head(owner, repo, pr)
        except Exception:
            head = None
    if not head:
        return
    ok = sum(1 for r in runs
             if (r.get("conclusion") or "") in ("success", "skipped", "neutral"))
    result = f"{ok}/{len(runs)} success" + (" (failures included)" if bad else "")
    try:
        subprocess.run([sys.executable, VERIFY_RECORD, "put", owner, repo,
                        str(pr), head, "ci", result, "ci_wait"],
                       capture_output=True, timeout=30)
    except Exception:
        pass


def mark_lock_failed(lock, reason):
    """異常終了時にロックへ失敗マーカーを追記する（ロック自体は残す）。"""
    try:
        with open(lock, "a") as f:
            f.write(f"failed: {reason} at "
                    f"{datetime.now(timezone.utc).isoformat()}\n")
    except OSError:
        pass


def main():
    owner, repo, pr = sys.argv[1], sys.argv[2], int(sys.argv[3])
    interval = 120
    timeout = 2700
    if "--interval" in sys.argv:
        interval = int(sys.argv[sys.argv.index("--interval") + 1])
    if "--timeout" in sys.argv:
        timeout = int(sys.argv[sys.argv.index("--timeout") + 1])
    lock = acquire_lock(owner, repo, pr)
    if lock is None:
        print(f"already waiting for {owner}/{repo}#{pr} (another ci_wait is running)")
        return 4
    try:
        code = wait_loop(owner, repo, pr, interval, timeout)
    except Exception as e:
        # 例外死ではロックを消さない（sweep の死活検知に拾わせる）
        mark_lock_failed(lock, f"{type(e).__name__}: {e}")
        raise
    if code == 2:
        # タイムアウトは結果を台帳へ記録できていない＝未完了として残す
        mark_lock_failed(lock, f"timeout after {timeout}s")
        return code
    try:
        os.unlink(lock)
    except OSError:
        pass
    return code


def wait_loop(owner, repo, pr, interval, timeout):
    start = time.time()
    while True:
        runs = check_runs(owner, repo, pr)
        if runs and all(r["status"] == "completed" for r in runs):
            bad = False
            for r in sorted(runs, key=lambda x: x["name"]):
                s, e = parse(r.get("started_at")), parse(r.get("completed_at"))
                dur = f"{(e - s).total_seconds():.0f}s" if s and e else "-"
                concl = r.get("conclusion") or "-"
                if concl not in ("success", "skipped", "neutral"):
                    bad = True
                print(f"{r['name']:20s} {concl:10s} {dur}")
            print(f"all_completed={len(runs)} elapsed={time.time() - start:.0f}s")
            record_result(owner, repo, pr, runs, bad)
            return 3 if bad else 0
        if time.time() - start > timeout:
            done = sum(1 for r in runs if r["status"] == "completed")
            print(f"timeout: {done}/{len(runs)} completed")
            return 2
        time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
