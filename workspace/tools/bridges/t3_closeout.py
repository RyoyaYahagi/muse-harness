#!/usr/bin/env python3
"""t3_closeout.py — 意図的に T3 スレッドを畳むときの closeout 一括実行。

背景（2000-01-01 の事故）：相談便を別レーンへ組み直す際、旧スレッドを
bridges.py t3 stop で止め、watch_wait を kill して放置したため、終端状態が
ack も理由も無いまま第2層の中継で届き、窓口が一次情報から再調査する羽目に
なった。意図的な停止は「止めて終わり」ではなく、終端確認 -> ack -> settle
までが1セット。このスクリプトはその3点を冪等に実行し、結果を1行 JSON で出す。

使い方: t3_closeout.py <thread_id> [--wait-sec N]
  - 最新 run が終端でなければ stop を送る（既に終端なら送らない）
  - 終端を poll で確認する（上限 --wait-sec、既定 120 秒）
  - watch_ack.py ack を行う（ack 済みなら何もしない）
  - bridges.py t3 settle を行う
  - 最終状態を検証し、要約を JSON 1行で stdout に出す
"""
import argparse
import json
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NON_TERMINAL = {"running", "queued", "pending", "created", "in_progress",
                "waiting", "submitted"}


def run_cmd(args):
    return subprocess.run(args, capture_output=True, text=True, timeout=180)


def latest_status(tid):
    out = run_cmd(["python3", f"{HERE}/bridges.py", "t3", "poll", tid,
                   "--wait", "5"])
    try:
        data = json.loads(out.stdout)
    except Exception:
        return None
    found = []

    def walk(node):
        if isinstance(node, dict):
            if "latest" in node and isinstance(node["latest"], dict):
                found.append(node["latest"].get("status"))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return found[0] if found else None


def is_acked(tid):
    out = run_cmd(["python3", f"{HERE}/watch_ack.py", "is-acked", tid])
    return out.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("thread_id")
    ap.add_argument("--wait-sec", type=int, default=120)
    a = ap.parse_args()
    tid = a.thread_id
    summary = {"thread_id": tid, "stopped_by_closeout": False}

    status = latest_status(tid)
    if status is None:
        summary["ok"] = False
        summary["error"] = "poll did not return a run status"
        print(json.dumps(summary, ensure_ascii=False))
        return 1
    if status not in NON_TERMINAL:
        summary["note"] = "already terminal; stop skipped"
    else:
        run_cmd(["python3", f"{HERE}/bridges.py", "t3", "stop", tid])
        summary["stopped_by_closeout"] = True
        deadline = time.time() + a.wait_sec
        while status in NON_TERMINAL and time.time() < deadline:
            time.sleep(5)
            status = latest_status(tid)
    summary["final_status"] = status
    if status in NON_TERMINAL:
        summary["ok"] = False
        summary["error"] = "run did not reach a terminal state in time"
        print(json.dumps(summary, ensure_ascii=False))
        return 1

    if is_acked(tid):
        summary["acked"] = True
        summary["ack_note"] = "already acked"
    else:
        run_cmd(["python3", f"{HERE}/watch_ack.py", "ack", tid])
        summary["acked"] = is_acked(tid)

    settle = run_cmd(["python3", f"{HERE}/bridges.py", "t3", "settle", tid])
    summary["settle_rc"] = settle.returncode
    check = run_cmd(["python3", f"{HERE}/bridges.py", "t3", "settle-check",
                     tid])
    summary["settle_check_tail"] = (check.stdout or check.stderr).strip()[-200:]

    summary["ok"] = bool(summary.get("acked")) and settle.returncode == 0
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
