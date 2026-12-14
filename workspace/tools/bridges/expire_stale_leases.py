#!/usr/bin/env python3
"""expire_stale_leases.py — 止まった Fast Path の waiting lease を expired にする。

~/hooks/state/fast-wait-<tid>.json のうち、state が waiting のまま
heartbeat_at が閾値を超えて更新されていないものを expired に書き換える
だけの定期ジョブ（5分ごと＋再配置直後の起動時）。VM の再配置で背景
プロセスが止まると lease が waiting のまま残り、fastpath_stats の
stale_waiting_lease になる。

やらないこと: 再送・poll のやり直し・ack。配送は第2層（watch_ack.py
due）の担当で、ここから配送すると二重配送が増える。lease を expired に
すると fastpath_lease が None を返し、第2層が通常どおり wake する。

閾値 = max(heartbeat 間隔 × 3, 300 秒)。heartbeat は watch_wait の poll
1周ごと（POLL_WAIT 秒、既定 50）に更新される。これより短い閾値にすると
正常に long poll 中の waiter を止めてしまう。

壊れた・読めない・heartbeat の無い lease は触らない（第2層が fail-closed
で既に通常 wake 扱いにしており、ここで直す根拠が無い）。

使い方: expire_stale_leases.py [--dry-run]
出力: JSON 1行 {"expired": [...], "checked": N, "threshold_secs": S, ...}
"""
import argparse, json, os, sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_ack as wa
import watch_wait as ww

MIN_THRESHOLD_SECS = 300
HEARTBEATS_BEFORE_STALE = 3


def threshold_secs():
    return max(ww.POLL_WAIT * HEARTBEATS_BEFORE_STALE, MIN_THRESHOLD_SECS)


def load_lease(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def heartbeat_age(lease, now):
    """waiting かつ heartbeat が読める lease の経過秒。それ以外は None。"""
    if lease is None or lease.get("state") != "waiting":
        return None
    try:
        hb = datetime.fromisoformat(
            str(lease.get("heartbeat_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if hb.tzinfo is None:
        hb = hb.replace(tzinfo=timezone.utc)
    return (now - hb).total_seconds()


def lease_tid(name):
    # 書き戻し先は中身の thread_id でなくファイル名の方（lease の鍵）。
    return name[len("fast-wait-"):-len(".json")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    limit = threshold_secs()
    now = datetime.now(timezone.utc)
    expired, checked = [], 0
    names = []
    if os.path.isdir(wa.STATE_DIR):
        names = sorted(n for n in os.listdir(wa.STATE_DIR)
                       if n.startswith("fast-wait-") and n.endswith(".json"))
    for name in names:
        path = os.path.join(wa.STATE_DIR, name)
        checked += 1
        age = heartbeat_age(load_lease(path), now)
        if age is None or age <= limit:
            continue
        if not args.dry_run:
            # 走査から書き込みまでの間に生きた waiter が更新していたら、
            # 上書きしない（読み直して同じ判定を満たすときだけ書く）。
            lease = load_lease(path)
            age = heartbeat_age(lease, datetime.now(timezone.utc))
            if age is None or age <= limit:
                continue
            lease["state"] = "expired"
            lease["expired_at"] = datetime.now(timezone.utc).isoformat()
            lease["expired_reason"] = "stale_heartbeat"
            ww.write_lease(lease_tid(name), lease)
        expired.append(lease_tid(name))
    print(json.dumps({"expired": expired, "checked": checked,
                      "threshold_secs": limit, "dry_run": args.dry_run},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
