#!/usr/bin/env python3
"""Write-ahead journal for T3 thread creation.

T3 thread creation is not idempotent, and a Muse service restart can lose
the create call's result. To keep dispatches recoverable, record the intent
BEFORE calling create and the outcome right after:

  dispatch_journal.py intent "<title>" <brief-file>
  dispatch_journal.py done   "<title>" <thread-id>
  dispatch_journal.py note   "<title>" <free text status>
  dispatch_journal.py pending   # intents with no outcome yet
  dispatch_journal.py count <thread-id>        # そのスレッドの差し戻し回数
  dispatch_journal.py count --work-key <key>   # 作業チェーン単位の差し戻し回数

差し戻しの数え方（2000-01-01 導入、2000-01-01 第2弾A1で改訂）：
格上げ判定で数えるのは窓口または CI が弾いて差し戻した回数だけ。
実施者の自己修正は run の内側でジャーナルに現れないため数に入らない。

新区分（2000-01-01 以降、bridges.py t3 dispatch の --kind は必須）：
  continuation      段階作業の次ステップ（差し戻しではない）
  correction-ci     CI が弾いて差し戻した便
  correction-review 窓口またはレビューが弾いて差し戻した便
格上げ閾値：correction-review が1回、または correction-ci が2回で
「格上げを検討」の警告を出す（終了コードは 0 のまま）。

旧区分（履歴）との対応（読み取り側の互換のため、ここを正本とする）：
  correction    種別不明の差し戻し → correction-ci の実効カウントに合算
                （分割前の「correction 2回で警告」と等価になる）
  new           スレッドへの初回送信 → 差し戻しではない
  unspecified   --kind 無指定 → 差し戻しとして数えない（必須化の動機
                となった盲点そのもの。以後の新規記録では発生しない）
  continuation  新旧で同じ意味 → 差し戻しではない

bridges.py は correction-* の dispatch 記録時に同じ数え方で自動集計し、
結果 JSON と警告をその場で出す。本コマンドは事後の確認・集計用。

Journal: ~/hooks/state/dispatch-journal.jsonl (append-only).
"""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

JOURNAL = Path.home() / "hooks" / "state" / "dispatch-journal.jsonl"
JST = timezone(timedelta(hours=9))


def now():
    return datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S JST")


def append(rec):
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    with JOURNAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load():
    if not JOURNAL.exists():
        return []
    return [json.loads(l) for l in JOURNAL.read_text(encoding="utf-8").splitlines() if l.strip()]


# Escalation thresholds (mirror of bridges.py, 2000-01-01): a review
# bounce escalates at 1, CI bounces (legacy "correction" included) at 2.
ESCALATE_REVIEW_AT = 1
ESCALATE_CI_AT = 2


def correction_counts(recs, thread_id=None, work_key=None):
    """Count one work chain's bounces. The chain is identified by
    work_key when given, else by thread_id. The new/old kind mapping
    is documented in the module docstring (this file is its master)."""
    counts = {"correction-review": 0, "correction-ci": 0,
              "correction-legacy": 0}
    for r in recs:
        if r.get("kind") != "intent" or r.get("op") != "dispatch":
            continue
        if work_key is not None:
            if r.get("work_key") != work_key:
                continue
        elif r.get("thread_id") != thread_id:
            continue
        dk = r.get("dispatch_kind")
        if dk in counts:
            counts[dk] += 1
        elif dk == "correction":
            counts["correction-legacy"] += 1
    return counts


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "intent" and len(sys.argv) == 4:
        append({"kind": "intent", "at": now(), "title": sys.argv[2], "brief": sys.argv[3]})
        print("intent recorded")
    elif cmd == "done" and len(sys.argv) == 4:
        append({"kind": "done", "at": now(), "title": sys.argv[2], "thread_id": sys.argv[3]})
        print("done recorded")
    elif cmd == "note" and len(sys.argv) == 4:
        append({"kind": "note", "at": now(), "title": sys.argv[2], "note": sys.argv[3]})
        print("note recorded")
    elif cmd == "pending":
        recs = load()
        closed_keys = {r.get("key") for r in recs
                       if r["kind"] in ("done", "note") and r.get("key")}
        closed_titles = {r["title"] for r in recs
                         if r["kind"] in ("done", "note") and r.get("title")}
        pend = [r for r in recs if r["kind"] == "intent"
                and r.get("key") not in closed_keys
                and r.get("title") not in closed_titles]
        if not pend:
            print("no pending intents")
        for r in pend:
            label = r.get("title") or f'dispatch to {r.get("thread_id", "?")}'
            print(f'{r["at"]}  {label}  brief={r.get("brief", "")}')
    elif cmd == "count" and (len(sys.argv) == 3
                             or (len(sys.argv) == 4
                                 and sys.argv[2] == "--work-key")):
        if len(sys.argv) == 4:
            label = f"work-key={sys.argv[3]}"
            counts = correction_counts(load(), work_key=sys.argv[3])
        else:
            label = f"thread={sys.argv[2][:8]}"
            counts = correction_counts(load(), thread_id=sys.argv[2])
        eff_ci = counts["correction-ci"] + counts["correction-legacy"]
        total = counts["correction-review"] + eff_ci
        print(f"{label} corrections={total} "
              f"(review={counts['correction-review']} "
              f"ci={counts['correction-ci']} "
              f"legacy={counts['correction-legacy']})")
        if counts["correction-review"] >= ESCALATE_REVIEW_AT:
            print("WARN: correction-review が1回以上。格上げ（<light-model>→<mid-model> 等）対象")
        if eff_ci >= ESCALATE_CI_AT:
            print("WARN: correction-ci（旧 correction 合算）が2回以上。格上げ（<light-model>→<mid-model> 等）を検討すること")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
