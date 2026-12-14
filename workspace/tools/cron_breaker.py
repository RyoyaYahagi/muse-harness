#!/usr/bin/env python3
"""cron_breaker.py — 定時ジョブ前段のサーキットブレーカー共通ヘルパー。

なぜ要るか：日次集計は翌朝検知であり、夜間の連続失敗による枠溶けを
止められない。「22時以降通知ゼロ」と「枠枯渇防止」を新規常駐基盤なしで
両立するには、ジョブ自身の前段で無音に自動停止する部品が要る
（<strong-model> トークン物差し最終形、2000-01-01 本人承認）。

使い方（ジョブ本体の冒頭と末尾から呼ぶ）:
  cron_breaker.py check <job>       tripped なら exit 3（ジョブは無音で
                                    全手順を省略する）。正常なら exit 0
  cron_breaker.py record-ok <job>   連続失敗カウンタを 0 に戻す
  cron_breaker.py record-fail <job> [--error 要点]
                                    連続失敗 +1。3回で tripped
  cron_breaker.py reset <job>       人間が原因を直した後の手動解除
  cron_breaker.py status [<job>]    状態の表示
  cron_breaker.py flag <job> --llm-called <true|false>
                             --action-taken <true|false>
                                    実行フラグを job-run-flags.jsonl へ
                                    1行追記（週次の空振り率の材料）

自動解除はしない：record-ok は tripped を解除しない。原因未修正のまま
翌日再暴走するのを防ぐため、解除は reset（人間の操作）だけに限る。

状態: ~/hooks/state/cron-breaker/<job>.json
実行フラグ: ~/hooks/state/job-run-flags.jsonl
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATE_DIR = Path.home() / "hooks" / "state" / "cron-breaker"
FLAGS_PATH = Path.home() / "hooks" / "state" / "job-run-flags.jsonl"
TRIP_THRESHOLD = 3
JST = timezone(timedelta(hours=9))


def _path(job):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", job)
    return STATE_DIR / f"{safe}.json"


def _load(job):
    try:
        return json.loads(_path(job).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"job": job, "consecutive_failures": 0, "tripped": False,
                "tripped_at": None, "last_error": None,
                "last_ok_at": None, "last_fail_at": None}


def _save(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now(JST).isoformat(timespec="seconds")
    path = _path(state["job"])
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "record-ok", "record-fail", "reset"):
        p = sub.add_parser(name)
        p.add_argument("job")
        if name == "record-fail":
            p.add_argument("--error", default=None)
    p = sub.add_parser("status")
    p.add_argument("job", nargs="?")
    p = sub.add_parser("flag")
    p.add_argument("job")
    p.add_argument("--llm-called", required=True,
                   choices=("true", "false"))
    p.add_argument("--action-taken", required=True,
                   choices=("true", "false"))
    args = ap.parse_args()

    if args.cmd == "flag":
        # 記録口をこの1か所に寄せるため、空振り率の材料は各ジョブが
        # 個別ファイルを持たず、ここへ1行ずつ追記する形に統一する。
        row = {"job": args.job,
               "ts": datetime.now(JST).isoformat(timespec="seconds"),
               "llm_called": args.llm_called == "true",
               "action_taken": args.action_taken == "true"}
        FLAGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with FLAGS_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False))
        return 0

    if args.cmd == "status":
        if args.job:
            print(json.dumps(_load(args.job), ensure_ascii=False, indent=1))
        else:
            out = []
            if STATE_DIR.is_dir():
                for f in sorted(STATE_DIR.glob("*.json")):
                    try:
                        out.append(json.loads(f.read_text(encoding="utf-8")))
                    except ValueError:
                        continue
            print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0

    state = _load(args.job)
    now = datetime.now(JST).isoformat(timespec="seconds")
    if args.cmd == "check":
        print(json.dumps(state, ensure_ascii=False))
        return 3 if state.get("tripped") else 0
    if args.cmd == "record-ok":
        state["consecutive_failures"] = 0
        state["last_ok_at"] = now
        _save(state)
    elif args.cmd == "record-fail":
        state["consecutive_failures"] = \
            int(state.get("consecutive_failures") or 0) + 1
        state["last_fail_at"] = now
        if args.error:
            state["last_error"] = args.error[:500]
        if state["consecutive_failures"] >= TRIP_THRESHOLD \
                and not state.get("tripped"):
            state["tripped"] = True
            state["tripped_at"] = now
        _save(state)
    elif args.cmd == "reset":
        state["tripped"] = False
        state["tripped_at"] = None
        state["consecutive_failures"] = 0
        _save(state)
    print(json.dumps(state, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
