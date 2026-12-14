#!/usr/bin/env python3
"""fastpath_stats.py — T3 Fast Path (案A 第1層) の配送集計と異常検出。

~/hooks/state/fastpath-deliveries.jsonl と watch-ledger.json と
fast-wait-*.json lease を突き合わせ、次を JSON で出す:
- result 別の件数と handed_off の waited_secs 中央値
- handed_off → ack の遅延中央値
- 異常: ack 遅延 600 秒超 (重複 wake の疑い。ただし lease に delivered_at
  があれば「消化待ち」として info へ分ける)、handed_off から1時間
  未 ack、poll 失敗で諦めた便、PID が死んだ waiting lease の残骸
- no_waiter: Fast Path 全チャット既定（2000-01-01の本人指示）以降に
  登録された user_waiting 便で、ack 済みなのに配送記録が1件も無いもの
  （waiter が起動されず dispatcher 経由で回収された形跡）

no_waiter の内訳（2000-01-01追加）: origin 別件数と、bridges.py が起動コマンドを
発行した便か（fastpath-issued.jsonl）の別。発行済みなのに起動されなかった便は
「通知が届いても無視された」、発行記録なしは適用前・bridges.py 経由でない・
コマンド非発行、と読む。適用後の効果判定は --since <適用時刻> で適用前の便を
窓から外して行う。

使い方: fastpath_stats.py [--days 2] [--since <ISO8601>]
"""
import argparse, glob, json, os, statistics, sys
from datetime import datetime, timedelta, timezone

STATE_DIR = os.path.expanduser("~/hooks/state")

# Fast Path 全チャット既定の本人指示（2000-01-01）の発効時刻。
# no_waiter 検知はこれ以降に登録された便だけを対象にする（移行期を数えない）。
MANDATE_FROM = datetime.fromisoformat(os.environ.get("FASTPATH_MANDATE_FROM", "2000-01-01T00:00:00+00:00"))

# waiter 起動コマンド発行の機械化（2000-01-01）発効時刻。
# これ以前に登録され発行記録も無い便は、起動されなかった証拠にならない
# （2000-01-01 日次確認: no_waiter 16件中12件がこれで誤検知だった）。
MECHANIZE_FROM = datetime.fromisoformat(os.environ.get("FASTPATH_MECHANIZE_FROM", "2000-01-01T00:00:00+00:00"))


def parse_iso(s):
    if not isinstance(s, str) or not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def delivered_evidence(tid, rec):
    """この配送記録の run について、手渡しが成功した証拠があるか。

    lease は同じスレッドの次の run で上書きされるため、ordinal が一致
    する delivered_at だけを証拠にする。読めない・食い違う場合は証拠なし
    （異常側に倒す）。lease は ~/hooks/state/fast-wait-<tid>.json。
    """
    try:
        with open(os.path.join(STATE_DIR, f"fast-wait-{tid}.json"),
                  encoding="utf-8") as fh:
            lease = json.load(fh)
    except Exception:
        return False
    if not isinstance(lease, dict):
        return False
    if parse_iso(lease.get("delivered_at") or "") is None:
        return False
    return rec.get("ordinal") is None or lease.get("ordinal") == rec["ordinal"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=2.0)
    ap.add_argument("--since", default=None)
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=args.days)
    if args.since:
        # 適用時刻より前に登録された便は旧実装の挙動なので、効果判定では
        # 窓から外す。--days より後ろを指す場合だけ窓を狭める。
        given = parse_iso(args.since)
        if given is None:
            print(f"ERROR: --since is not ISO8601: {args.since}",
                  file=sys.stderr)
            return 2
        since = max(since, given)

    deliveries = []
    dpath = os.path.join(STATE_DIR, "fastpath-deliveries.jsonl")
    if os.path.exists(dpath):
        with open(dpath, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                ts = parse_iso(rec.get("ts") or "")
                if ts is not None and ts >= since:
                    rec["_ts"] = ts
                    deliveries.append(rec)

    ledger = {}
    lpath = os.path.join(STATE_DIR, "watch-ledger.json")
    if os.path.exists(lpath):
        try:
            with open(lpath, encoding="utf-8") as fh:
                for e in json.load(fh).get("entries", []):
                    ledger[e.get("thread_id")] = e
        except Exception:
            pass

    counts = {}
    waited = []
    ack_delays = []
    anomalies = []
    info = []
    for rec in deliveries:
        result = rec.get("result") or "unknown"
        counts[result] = counts.get(result, 0) + 1
        tid = rec.get("thread_id")
        if result == "handed_off":
            if isinstance(rec.get("waited_secs"), (int, float)):
                waited.append(rec["waited_secs"])
            entry = ledger.get(tid) or {}
            acked = parse_iso(entry.get("acked_at") or "")
            # 台帳の acked_at はスレッドの最新 ack 1件だけを持つ。過去
            # ordinal の配送と比べると継続派遣のたびに偽の late_ack が
            # 積み上がる（2000-01-01: 44件全部がこれ。ack 対象 ordinal
            # 一致分だけなら遅延中央値 140.7秒→11.6秒、late は0件）。
            acked_ord = entry.get("acked_ordinal")
            rec_ord = rec.get("ordinal")
            if acked is not None and rec_ord is not None \
                    and acked_ord is not None and rec_ord < acked_ord:
                continue  # 後続 run で ack 済み。この配送自体は消化済み
            if acked is not None and not (
                    rec_ord is not None and acked_ord is not None
                    and rec_ord > acked_ord):
                delay = (acked - rec["_ts"]).total_seconds()
                if delay < 0:
                    continue  # テスト等で ack 済み run を再ハンドオフした分
                ack_delays.append(delay)
                if delay > 600:
                    item = {"thread_id": tid, "label": rec.get("label"),
                            "ack_delay_secs": round(delay)}
                    if delivered_evidence(tid, rec):
                        info.append({"kind": "late_ack_pending_consumption",
                                     **item})
                    else:
                        anomalies.append({"kind": "late_ack", **item})
            elif (now - rec["_ts"]).total_seconds() > 3600:
                anomalies.append({
                    "kind": "unacked_handoff", "thread_id": tid,
                    "label": rec.get("label"),
                    "age_secs": round((now - rec["_ts"]).total_seconds())})
        if result == "failed":
            anomalies.append({"kind": "fastpath_failed", "thread_id": tid,
                              "label": rec.get("label"),
                              "poll_error": rec.get("poll_error")})

    for path in glob.glob(os.path.join(STATE_DIR, "fast-wait-*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                lease = json.load(fh)
        except Exception:
            continue
        if lease.get("state") != "waiting":
            continue
        hb = parse_iso(lease.get("heartbeat_at") or "")
        pid = lease.get("pid")
        pid_alive = False
        if isinstance(pid, int):
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as fh:
                    pid_alive = b"watch_wait" in fh.read()
            except Exception:
                pid_alive = False
        if not pid_alive and hb is not None \
                and (now - hb).total_seconds() > 600:
            anomalies.append({
                "kind": "stale_waiting_lease",
                "thread_id": lease.get("thread_id"),
                "label": lease.get("label"),
                "heartbeat_age_secs": round((now - hb).total_seconds())})

    # no_waiter 検知: 既定発効後に登録された user_waiting 便で、ack 済み
    # なのに配送記録が無いもの。watch_wait が上限・失敗・時間切れで
    # 終わった場合も記録は残るため、「記録が無い」ことは機械的に
    # 判定できる。意図的に第2層へ委ねた便（長時間便等）も混ざり得る
    # ため、異常ではなく既定逸脱の兆候として label 付きで出す。
    delivered_threads = {rec.get("thread_id") for rec in deliveries}
    issued = {}
    ipath = os.path.join(STATE_DIR, "fastpath-issued.jsonl")
    if os.path.exists(ipath):
        with open(ipath, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if isinstance(rec, dict) and rec.get("thread_id"):
                    issued[rec["thread_id"]] = rec  # 台帳は最新の派遣に対応
    user_waiting_registered = 0
    no_waiter = []
    for e in ledger.values():
        if e.get("delivery_mode") != "user_waiting":
            continue
        reg = parse_iso(e.get("registered_at") or "")
        if reg is None or reg < MANDATE_FROM or reg < since:
            continue
        user_waiting_registered += 1
        if not e.get("acked_at"):
            continue
        if e.get("thread_id") in delivered_threads:
            continue
        rec = issued.get(e.get("thread_id"))
        if rec is None and reg < MECHANIZE_FROM:
            # 発行機械化前の便。起動されなかった証拠にならない。
            info.append({"kind": "no_waiter_pre_mechanize",
                         "thread_id": e.get("thread_id"),
                         "label": e.get("label")})
            continue
        # lease が残っていれば waiter は起動していた（途中で死んだ・
        # 期限切れ等で配送記録だけ無い）。no_waiter とは分ける。
        try:
            with open(os.path.join(
                    STATE_DIR, f"fast-wait-{e.get('thread_id')}.json"),
                    encoding="utf-8") as fh:
                lease = json.load(fh)
        except Exception:
            lease = None
        lease_started = parse_iso((lease or {}).get("started_at") or "")
        if lease_started is not None and \
                (lease_started - reg).total_seconds() >= -60:
            info.append({"kind": "waiter_lease_no_delivery",
                         "thread_id": e.get("thread_id"),
                         "label": e.get("label"),
                         "lease_state": lease.get("state"),
                         "expired_reason": lease.get("expired_reason")})
            continue
        no_waiter.append({"kind": "no_waiter",
                          "thread_id": e.get("thread_id"),
                          "label": e.get("label"),
                          "origin": e.get("origin"),
                          "cmd_issued": (rec.get("waiter_cmd_issued")
                                         if rec else None),
                          "origin_missing": (rec.get("origin_missing")
                                             if rec else None)})
    anomalies.extend(no_waiter)
    by_origin = {}
    for a in no_waiter:
        key = a["origin"] or "main"
        by_origin[key] = by_origin.get(key, 0) + 1

    out = {
        "window_days": args.days,
        "counts": counts,
        "window_since": args.since or since.isoformat(),
        "no_waiter_count": len(no_waiter),
        "no_waiter_by_origin": by_origin,
        "no_waiter_cmd_issued_count": sum(
            1 for a in no_waiter if a["cmd_issued"] is True),
        "no_waiter_origin_missing_count": sum(
            1 for a in no_waiter if a["origin_missing"] is True),
        "no_waiter_unrecorded_count": sum(
            1 for a in no_waiter if a["cmd_issued"] is None),
        "user_waiting_registered_count": user_waiting_registered,
        "median_waited_secs": (round(statistics.median(waited), 1)
                               if waited else None),
        "median_ack_delay_secs": (round(statistics.median(ack_delays), 1)
                                  if ack_delays else None),
        "anomalies": anomalies,
        "info": info,
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
