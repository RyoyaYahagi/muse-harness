#!/usr/bin/env python3
"""checkpoint_watch.py - 長い便の途中関所（中間報告）の台帳。

長い便（想定所要2時間超）では、ブリーフに中間報告（進捗・残件・ループや
停滞の兆候を区切りの良い地点で報告させる項目）を必須にする（2000-01-01、
AGENTS.md「委譲ブリーフとプレモータム」節）。窓口は dispatch 時にこの
台帳へ関所を登録し、監視フック t3-checkpoint-watch が5分間隔で確認する。
関所の時刻を過ぎても中間報告マーカー（既定は「中間報告」で、【】の有無を
問わない）がスレッドに無く、run がまだ動いていれば wake する。ack 方式で、窓口が ack するまで
10分間隔で再 wake し、6時間過ぎたら最終通知を出して引退する（完了監視
フックの ack 方式と同じ形）。

使い方:
  checkpoint_watch.py register <thread_id> <label> --at "YYYY-MM-DD HH:MM" [--marker STR]
  checkpoint_watch.py ack <thread_id>
  checkpoint_watch.py is-acked <thread_id>   ack 済みなら終了コード 0
  checkpoint_watch.py list
  checkpoint_watch.py check <thread_id>       登録・ack・フック・run 状態の一括検証
  checkpoint_watch.py due [--dry-run]        wake 対象の関所を JSON で出す
                                               （state の更新は dry-run ではしない）

台帳: ~/hooks/state/checkpoint-ledger.json
排他（2000-01-01追加）: 台帳の読み→変更→保存は fcntl.flock の排他ロック
（checkpoint-ledger.json.lock）の中で行い、保存用 tmp はプロセス固有名に
する（watch_ack.py と同じ並行競合対策）。due のネットワーク判定はロックの
外で行い、結果の適用だけをロック内で行う。
ack フラグ: ~/hooks/state/ack-checkpoint-<thread_id>（完了監視の ack-<tid>
とは別名にする。混同すると完了監視が引退する事故（2000-01-01）になる）

中間報告の検知：t3 messages の全件を取得し、登録時刻より後の assistant
メッセージにマーカー文字列が含まれるかで判定する。--after によるページング
は実測で機能しなかった（2000-01-01：タイムスタンプ・message_id ともに
count 0 を返す）ため全件取得する。関所の登録は長時間の便に限るため、
ポーリング回数は少なく、取得コストは許容範囲と判断した。
"""
import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

STATE_DIR = os.path.expanduser("~/hooks/state")
LEDGER = os.path.join(STATE_DIR, "checkpoint-ledger.json")
LOCK_PATH = LEDGER + ".lock"
BRIDGES = os.path.expanduser("~/workspace/tools/bridges/bridges.py")
JST = timezone(timedelta(hours=9))
MARKER_DEFAULT = r"(?:【)?中間報告(?:】)?"
REWAKE_SECS = 600
GIVE_UP_SECS = 6 * 3600


def now_utc():
    return datetime.now(timezone.utc)


def parse_jst(s):
    """'YYYY-MM-DD HH:MM'（JST）を UTC の datetime にする。"""
    dt = datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=JST)
    return dt.astimezone(timezone.utc)


def parse_iso(s):
    if s is None:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load():
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER))
    return {"entries": []}


def save(d):
    os.makedirs(STATE_DIR, exist_ok=True)
    # プロセス固有 tmp: 共有 tmp だと並行実行時に置き換え競合で
    # FileNotFoundError になる（2000-01-01 の flock 化とセット）。
    tmp = f"{LEDGER}.tmp.{os.getpid()}"
    try:
        with open(tmp, "w") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, LEDGER)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@contextlib.contextmanager
def ledger_lock():
    """台帳の read-modify-write を直列化する排他ロック。"""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOCK_PATH, "a+") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def latest_run(tid):
    """(ordinal, run_count, status) of the thread's latest run, or Nones."""
    try:
        out = subprocess.run(["python3", BRIDGES, "t3", "runs", tid],
                             capture_output=True, text=True, timeout=60).stdout
        d = json.loads(out[out.find("{"):])
        latest = d.get("latest") or {}
        return latest.get("ordinal"), d.get("run_count"), latest.get("status")
    except Exception:
        return None, None, None


def has_marker(tid, marker, since):
    """登録時刻より後のメッセージにマーカーがあるか。取得失敗は False
    ではなく None（判定不能）を返す。"""
    # 既定マーカーと旧台帳の「【中間報告】」/「中間報告」は、【】の有無を
    # 問わない正規表現へ統一する。カスタムマーカーは従来どおり文字列一致。
    if marker in (None, MARKER_DEFAULT, "【中間報告】", "中間報告"):
        pattern = MARKER_DEFAULT
    else:
        pattern = re.escape(marker)
    try:
        out = subprocess.run(["python3", BRIDGES, "t3", "messages", tid],
                             capture_output=True, text=True, timeout=120).stdout
        d = json.loads(out[out.find("{"):])
    except Exception:
        return None
    for m in d.get("messages", []):
        created = parse_iso(m.get("created_at"))
        if created is None or (since is not None and created <= since):
            continue
        if re.search(pattern, m.get("text") or ""):
            return True
    return False



def cmd_register(tid, label, at, marker):
    with ledger_lock():
        d = load()
        # watch_ack register と同じ事故対策：前回の ack ファイルと状態ファイルが
        # 残っていると監視が引退と誤判定するため、register 自身が掃除する。
        removed = []
        for stale in (os.path.join(STATE_DIR, f"ack-checkpoint-{tid}"),
                      os.path.join(STATE_DIR, f"checkpoint-{tid}.json")):
            if os.path.exists(stale):
                os.remove(stale)
                removed.append(os.path.basename(stale))
        entry = next((e for e in d["entries"] if e["thread_id"] == tid), None)
        rec = {"thread_id": tid, "label": label,
               "checkpoint_at": at.isoformat(), "marker": marker,
               "registered_at": now_utc().isoformat(),
               "acked_at": None, "last_wake_at": None,
               "first_overdue_at": None, "given_up": False}
        if entry is None:
            d["entries"].append(rec)
        else:
            entry.update(rec)
        save(d)
    note = f" (removed stale: {', '.join(removed)})" if removed else ""
    print(f"registered checkpoint {tid} at {at.astimezone(JST).strftime('%Y-%m-%d %H:%M JST')}{note}")
    return 0


def cmd_ack(tid):
    with ledger_lock():
        d = load()
        for e in d["entries"]:
            if e["thread_id"] == tid:
                e["acked_at"] = now_utc().isoformat()
        save(d)
        open(os.path.join(STATE_DIR, f"ack-checkpoint-{tid}"), "w").write(
            now_utc().isoformat())
    print(f"acked checkpoint {tid}")
    return 0


def cmd_due(dry):
    # 判定（ネットワーク呼び出し）はロック外、結果の適用だけロック内。
    # 計算中に ack が入ったエントリは適用対象から外し、ack を巻き戻さない。
    with ledger_lock():
        d = load()
    before = {e["thread_id"]: dict(e) for e in d["entries"]}
    now = now_utc()
    out = []
    changed = False
    for e in d["entries"]:
        if e.get("acked_at") or e.get("given_up"):
            continue
        if now < parse_iso(e["checkpoint_at"]):
            continue
        _o, _rc, status = latest_run(e["thread_id"])
        if status in ("completed", "failed", "cancelled", "canceled"):
            # run が終わっていれば関所は不要。完了監視フックの担当。
            # 黙って ack 扱いにして台帳から外す（削除ではなく ack 記録）。
            e["acked_at"] = now.isoformat()
            changed = True
            continue
        marker = has_marker(e["thread_id"], e.get("marker", MARKER_DEFAULT),
                            parse_iso(e.get("registered_at")))
        if marker is True:
            e["acked_at"] = now.isoformat()
            changed = True
            continue
        if marker is None:
            continue  # 判定不能のときは wake しない（次回ポーリングで再試行）
        if e.get("first_overdue_at") is None:
            e["first_overdue_at"] = now.isoformat()
            changed = True
        overdue_secs = (now - parse_iso(e["first_overdue_at"])).total_seconds()
        if overdue_secs > GIVE_UP_SECS:
            e["given_up"] = True
            changed = True
            out.append({"thread_id": e["thread_id"], "label": e["label"],
                        "checkpoint_at": e["checkpoint_at"], "final": True})
            continue
        last = parse_iso(e.get("last_wake_at"))
        if last is None or (now - last).total_seconds() >= REWAKE_SECS:
            if not dry:
                e["last_wake_at"] = now.isoformat()
                changed = True
            out.append({"thread_id": e["thread_id"], "label": e["label"],
                        "checkpoint_at": e["checkpoint_at"],
                        "overdue_minutes": int(overdue_secs // 60)})
    if changed and not dry:
        fields = ("acked_at", "first_overdue_at", "last_wake_at", "given_up")
        with ledger_lock():
            real = load()
            for e in real["entries"]:
                snap = next((x for x in d["entries"]
                             if x["thread_id"] == e["thread_id"]), None)
                orig = before.get(e["thread_id"])
                # ロック外の判定中に再登録されたら registered_at が変わる。
                # 旧関所向けの acked_at/given_up 等を新エントリへ書き戻さない。
                if (snap is None or orig is None or e.get("acked_at")
                        or e.get("registered_at") != orig.get("registered_at")):
                    continue
                for f in fields:
                    if snap.get(f) != orig.get(f):
                        e[f] = snap.get(f)
            save(real)
    print(json.dumps({"due": out}, ensure_ascii=False))
    return 0


def main():
    cmd = sys.argv[1]
    if cmd == "register":
        tid, label = sys.argv[2], sys.argv[3]
        if "--at" not in sys.argv:
            print("register requires --at \"YYYY-MM-DD HH:MM\" (JST)",
                  file=sys.stderr)
            return 1
        at = parse_jst(sys.argv[sys.argv.index("--at") + 1])
        marker = MARKER_DEFAULT
        if "--marker" in sys.argv:
            marker = sys.argv[sys.argv.index("--marker") + 1]
        return cmd_register(tid, label, at, marker)
    if cmd == "ack":
        return cmd_ack(sys.argv[2])
    if cmd == "due":
        return cmd_due("--dry-run" in sys.argv)
    d = load()
    if cmd == "is-acked":
        tid = sys.argv[2]
        acked = os.path.exists(os.path.join(STATE_DIR, f"ack-checkpoint-{tid}")) or \
            any(e["thread_id"] == tid and e["acked_at"] for e in d["entries"])
        return 0 if acked else 1
    elif cmd == "list":
        for e in d["entries"]:
            state = "ACKED" if e.get("acked_at") else ("GIVEN_UP" if e.get("given_up") else "OPEN")
            print(f"{state}  {e['thread_id']}  {e['label']}  checkpoint_at={e['checkpoint_at']}")
    elif cmd == "check":
        tid = sys.argv[2]
        problems = []
        entry = next((e for e in d["entries"] if e["thread_id"] == tid), None)
        if entry is None:
            problems.append("台帳に登録がない（register が必要）")
            print("NG: " + "\nNG: ".join(problems))
            return 1
        if entry.get("acked_at"):
            problems.append("台帳が ack 済みのまま（再登録でリセットが必要）")
        else:
            print(f"台帳: 登録済み・未 ack（{entry['label']}）")
        ack_path = os.path.join(STATE_DIR, f"ack-checkpoint-{tid}")
        if os.path.exists(ack_path):
            problems.append("ack ファイルが残っている（次回ポーリングで引退になる）")
        else:
            print("ack ファイル: なし")
        defs_dir = os.path.expanduser("~/hooks/definitions")
        found = False
        if os.path.isdir(defs_dir):
            for name in sorted(os.listdir(defs_dir)):
                if not name.endswith(".json"):
                    continue
                try:
                    dj = json.loads(open(os.path.join(defs_dir, name)).read())
                except Exception:
                    continue
                if dj.get("id") == "t3-checkpoint-watch" and dj.get("enabled"):
                    found = True
        if found:
            print("フック定義: t3-checkpoint-watch が enabled")
        else:
            problems.append("フック t3-checkpoint-watch が無いか disabled")
        ordinal, _rc, status = latest_run(tid)
        if ordinal is not None:
            print(f"最新 run: #{ordinal} {status}")
        marker = has_marker(tid, entry.get("marker", MARKER_DEFAULT),
                            parse_iso(entry.get("registered_at")))
        if marker is True:
            print(f"中間報告マーカー: あり（{entry.get('marker', MARKER_DEFAULT)}）")
        elif marker is False:
            print("中間報告マーカー: なし")
        else:
            problems.append("メッセージ取得に失敗しマーカー判定ができない")
        for p in problems:
            print(f"NG: {p}")
        if problems:
            return 1
        print("check OK: 関所の監視は有効")
    else:
        print("unknown command", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
