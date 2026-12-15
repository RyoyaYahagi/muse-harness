#!/usr/bin/env python3
"""watch_wait.py — T3 Fast Path waiter (案A 第1層, 2000-01-01).

派遣元チャットが T3 派遣直後に背景 exec で起動する非 LLM の待ち受け。
既存の poll (bridges.py t3 poll --last-report) で対象スレッドの新 run が
終端するのを待ち、最終報告を保存して ack せずに終了する。終了時の
stdout が背景 exec の完了 handoff として派遣元チャットへ届く。

lease ファイル ~/hooks/state/fast-wait-<tid>.json を周期的に更新し、
watch_ack.py due は lease が生きている間そのスレッドを wake 対象から
外す (協調の正本は watch_ack.fastpath_lease)。lease が壊れた・失効
した場合は due が通常どおり wake する (fail-closed)。

使い方:
  watch_wait.py --thread <tid> --after-ordinal <N> [--label <label>]
                [--origin <id>] [--max-wait 3600] [--grace 90] [--cap 10]
                [--detached]
  watch_wait.py --thread <tid> --check-lease
                起動検証。生きた waiter の lease があれば LEASE_OK（終了コード
                0）、無ければ LEASE_MISSING（終了コード 3）。bridges.py の
                create／dispatch が出力に載せる verify_cmd はこれ。

--detached は bridges.py の自動起動用（setsid + nohup、stdout はログファイル）。
この起動形では終了時の stdout が派遣元チャットに届かないため、終端を検知
しても handed_off（猶予窓）と delivered_at は立てない。届いていない配送を
「手渡し済み」と主張すると、第2層を猶予の間だけ止めてしまう。state は
detected にして、第2層が通常どおり即座に wake する（fail-closed）。手動の
前景 waiter が同じスレッドの lease を取ったら、detached 側は黙って退く。

終了コード: 0 = ハンドオフ/タイムアウト/上限スキップ (いずれも stdout に
種別行を出す), 1 = poll 連続失敗で Fast Path を諦めた (第2層が引き継ぐ)。
"""
import argparse, json, os, sys, time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_ack as wa

POLL_WAIT = 50
MAX_POLL_FAILURES = 5


def now_dt():
    return datetime.now(timezone.utc)


def lease_path(tid):
    return os.path.join(wa.STATE_DIR, f"fast-wait-{tid}.json")


def write_lease(tid, data):
    os.makedirs(wa.STATE_DIR, exist_ok=True)
    path = lease_path(tid)
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, path)


def foreign_owner(tid):
    """lease が別プロセスの waiting / handed_off になっていれば True。

    後から前景で起動された手動 waiter が lease を取った場合、detached
    側がそれを上書きすると手渡し済みの印が消えて二重 wake になる。
    読めない・無い lease は「他者が持っている」とは見なさない。
    """
    try:
        with open(lease_path(tid), encoding="utf-8") as fh:
            cur = json.load(fh)
    except Exception:
        return False
    return (isinstance(cur, dict) and cur.get("pid") != os.getpid()
            and cur.get("state") in ("waiting", "handed_off"))


def format_stopvalve(sv, limit_bytes=1024):
    """stopvalve 同梱行の上限 (Stage 2, 2000-01-01)。handoff 全体を
    要点抜粋3KB＋メタ情報に固定する I/O 境界の一部で、停止弁の
    handoff 本文が長い場合に stdout が膨らまないよう切り詰める。
    全文は t3 stopvalve / collect 側で読める。"""
    line = "stopvalve: " + json.dumps(sv, ensure_ascii=False)
    data = line.encode("utf-8")
    if len(data) <= limit_bytes:
        return line
    cut = data[:limit_bytes - 32].decode("utf-8", "ignore")
    return cut + "…(truncated)"


def log_delivery(rec):
    path = os.path.join(wa.STATE_DIR, "fastpath-deliveries.jsonl")
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thread", required=True)
    ap.add_argument("--after-ordinal", type=int, default=0)
    ap.add_argument("--label", default="")
    ap.add_argument("--origin", default="")
    ap.add_argument("--max-wait", type=int, default=3600)
    ap.add_argument("--grace", type=int, default=90)
    ap.add_argument("--cap", type=int, default=10)
    ap.add_argument("--detached", action="store_true")
    ap.add_argument("--check-lease", action="store_true")
    args = ap.parse_args()
    if args.check_lease:
        # origin を要求しない読み取り専用の分岐。起動検証を「ファイルが
        # あるか」でなく「生きた waiter か」で行う（前の派遣の handed_off
        # lease が残っていても、待ち受けが居る証拠にはならない）。
        live = wa.fastpath_lease(args.thread)
        if live and live.get("state") == "waiting":
            print(f"LEASE_OK thread={args.thread} pid={live.get('pid')}")
            return 0
        print(f"LEASE_MISSING thread={args.thread}")
        return 3
    if not args.origin:
        # origin is the layer-2 wake destination. Without it, a lost layer-1
        # delivery (stdout not reaching the dispatching chat) can never be
        # re-delivered, and the failure stays invisible until a manual check
        # (2000-01-01 incident: failed run detected in under a minute, noticed a long while
        # later). Fail loudly at launch instead.
        print("ERROR: --origin is required (chat_id of the dispatching chat, "
              "or 'main'). A watcher without origin has no re-delivery "
              "destination if its stdout is lost.", file=sys.stderr)
        return 2
    tid = args.thread
    started = now_dt()

    # 既に生きた waiter が居るなら重ねない。同じ終端を2本が検知すると、
    # 手渡しが二重になり得る。前景同士は「同じ派遣」（after_ordinal が一致）
    # のときだけ重複と見なす：別派遣の生きた waiter を理由に新しい waiter を
    # 退かせると、その派遣は黙って第2層へ落ちる。lease に after_ordinal が
    # 無い旧 waiter は比較できないので重複扱いにしない（従来どおり）。
    other = wa.fastpath_lease(tid)
    if other and other.get("state") == "waiting" \
            and other.get("pid") != os.getpid():
        same_dispatch = other.get("after_ordinal") == args.after_ordinal
        if args.detached or same_dispatch:
            print(f"FASTPATH_SKIPPED duplicate thread={tid} "
                  f"pid={other.get('pid')}")
            log_delivery({"ts": started.isoformat(), "thread_id": tid,
                          "label": args.label, "origin": args.origin,
                          "result": "skipped_duplicate"})
            return 0

    # 同時起動上限: 生きている他 lease が cap 以上なら第2層へ委ねる。
    live = 0
    if os.path.isdir(wa.STATE_DIR):
        for name in os.listdir(wa.STATE_DIR):
            if name.startswith("fast-wait-") and name.endswith(".json"):
                other = name[len("fast-wait-"):-len(".json")]
                other_lease = wa.fastpath_lease(other) if other != tid else None
                # 切り離し waiter は上限の枠を前景 waiter から奪わない。
                # 派遣のたびに1時間生きる切り離し側が枠を埋めると、手渡しの
                # できる前景 waiter の方が skipped_cap で弾かれてしまう。
                if other_lease and (args.detached
                                    or not other_lease.get("detached")):
                    live += 1
    if live >= args.cap:
        print(f"FASTPATH_SKIPPED cap thread={tid} live={live}")
        log_delivery({"ts": started.isoformat(), "thread_id": tid,
                      "label": args.label, "origin": args.origin,
                      "result": "skipped_cap", "live": live})
        return 0

    lease = {"pid": os.getpid(), "thread_id": tid, "label": args.label,
             "origin": args.origin, "state": "waiting",
             "after_ordinal": args.after_ordinal,
             "started_at": started.isoformat(),
             "heartbeat_at": started.isoformat()}
    if args.detached:
        lease["detached"] = True
    write_lease(tid, lease)

    known = args.after_ordinal
    deadline = time.monotonic() + args.max_wait
    failures = 0
    while time.monotonic() < deadline:
        resp = wa.fetch_poll([(tid, known)], POLL_WAIT)
        if args.detached and foreign_owner(tid):
            print(f"FASTPATH_YIELDED thread={tid}")
            return 0
        lease["heartbeat_at"] = now_dt().isoformat()
        write_lease(tid, lease)
        if resp is None:
            failures += 1
            if failures >= MAX_POLL_FAILURES:
                lease["state"] = "failed"
                lease["failed_at"] = now_dt().isoformat()
                lease["poll_error"] = wa.LAST_BRIDGES_ERROR
                write_lease(tid, lease)
                print(f"FASTPATH_FAILED thread={tid} poll_failures={failures}")
                log_delivery({"ts": now_dt().isoformat(), "thread_id": tid,
                              "label": args.label, "origin": args.origin,
                              "result": "failed",
                              "poll_error": wa.LAST_BRIDGES_ERROR})
                return 1
            time.sleep(5)
            continue
        failures = 0
        for row in resp.get("changed") or []:
            if row.get("thread_id") != tid:
                continue
            latest = row.get("latest") or {}
            ordinal = latest.get("ordinal")
            status = latest.get("status")
            if ordinal is not None and ordinal > known \
                    and status not in wa.TERMINAL:
                known = ordinal
            if ordinal is None or ordinal <= args.after_ordinal \
                    or status not in wa.TERMINAL:
                continue
            # 停止弁の理由（poll 行同梱）。行に無く異常終端なら runs
            # 照会で補う：理由なしの Provider error 143 だけを手渡さない。
            sv = row.get("stopvalve")
            if not isinstance(sv, dict) and status != "completed":
                sv = wa.fetch_stopvalve(tid)
            if not isinstance(sv, dict):
                sv = None
            if args.detached:
                # stdout が派遣元に届かない起動形。手渡しは主張せず、
                # 第2層が即座に引き継げる state に倒して終える。
                detected = now_dt()
                lease["state"] = "detected"
                lease["ordinal"] = ordinal
                lease["status"] = status
                lease["detected_at"] = detected.isoformat()
                write_lease(tid, lease)
                waited = (detected - started).total_seconds()
                log_delivery({"ts": detected.isoformat(), "thread_id": tid,
                              "label": args.label, "origin": args.origin,
                              "result": "detached_terminal",
                              "ordinal": ordinal, "status": status,
                              "waited_secs": waited})
                print(f"FASTPATH_DETACHED_TERMINAL thread={tid} "
                      f"ordinal={ordinal} status={status} "
                      f"waited_secs={waited:.1f}")
                if sv is not None:
                    print(format_stopvalve(sv))
                return 0
            # 終端検知: 報告を取り、lease を handed_off にして終了する。
            fr = row.get("final_report")
            text = None
            if fr and fr.get("assistant_count") == 1 and fr.get("text"):
                text = fr["text"]
            if text is None:
                text = wa.fetch_last_report(tid)
            item = {"thread_id": tid, "ordinal": ordinal}
            wa.attach_report(item, text, dry=False)
            detected = now_dt()
            lease["state"] = "handed_off"
            lease["ordinal"] = ordinal
            lease["status"] = status
            lease["handed_off_at"] = detected.isoformat()
            lease["grace_until"] = (
                detected + timedelta(seconds=args.grace)).isoformat()
            write_lease(tid, lease)
            waited = (detected - started).total_seconds()
            log_delivery({"ts": detected.isoformat(), "thread_id": tid,
                          "label": args.label, "origin": args.origin,
                          "result": "handed_off", "ordinal": ordinal,
                          "status": status, "waited_secs": waited})
            print(f"FASTPATH_HANDOFF thread={tid} ordinal={ordinal} "
                  f"status={status} waited_secs={waited:.1f}")
            if sv is not None:
                print(format_stopvalve(sv))
            # 回収は要点抜粋+パスが既定 (2000-01-01 スライサー)。
            # ack だけなら watch_ack、lengths 検査込みの再回収や
            # 判断級の原文確認が要る場合だけ collect を使う。
            print(f"ack command: python3 "
                  f"{os.path.join(os.path.dirname(os.path.abspath(__file__)), 'watch_ack.py')} "
                  f"ack {tid}")
            print(f"collect command (lengths+slice+ack in one): python3 "
                  f"{os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bridges.py')} "
                  f"t3 collect {tid} --ack")
            if item.get("last_report_path"):
                print(f"report_path: {item['last_report_path']}")
            if item.get("report_chars") is not None:
                print(f"report_chars: {item['report_chars']} "
                      f"excerpt_kind: {item.get('excerpt_kind')} "
                      f"truncated: {item.get('report_truncated')}")
            if item.get("last_report"):
                print("--- final report excerpt (full text in "
                      "report_path) ---")
                print(item["last_report"])
            # 手渡しの成功＝出力を書き切れたこと。日次チェックが late_ack を
            # 「届いて消化待ち」と「届いた証拠なし」に分けるための記録だけで、
            # state・grace_until は変えない（第2層の判定は不変）。
            try:
                sys.stdout.flush()
            except Exception:
                return 0
            try:
                lease["delivered_at"] = now_dt().isoformat()
                write_lease(tid, lease)
            except Exception:
                pass
            return 0
    lease["state"] = "expired"
    lease["expired_at"] = now_dt().isoformat()
    write_lease(tid, lease)
    print(f"FASTPATH_TIMEOUT thread={tid} max_wait={args.max_wait}")
    log_delivery({"ts": now_dt().isoformat(), "thread_id": tid,
                  "label": args.label, "origin": args.origin,
                  "result": "timeout"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
