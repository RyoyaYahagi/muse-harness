#!/usr/bin/env python3
"""settle_sweep.py — 完了したのに閉じられていない委譲スレッドの一掃。

なぜ要るか：結果を速い経路（Fast Path）などで消費した便は、
棚卸しの段が踏まれないまま「未処理」の状態で残り、溜まっていく。
この掃除はその機械的な受け皿で、サーバー側の状態 DB を読み取り
専用で列挙し、最新の run が完了しているものだけを残し、基盤側の
ブロッカー確認（settle-check）を通ったものを基盤 CLI 経由で
閉じる。

対象外（設計として触らない）:
- 最新 run が完了していないもの（まだ動いている）;
- ブロッカーがあるもの（未マージの PR、未完のサブエージェント、
  未解決の要求、自動クローズ無効、固定表示）— 人が見る;
- ID の形式が基盤 CLI の受け付ける形でないもの。件数だけ数えて
  可視化し、失敗にはしない。

環境依存は環境変数で受ける（SETTLE_SWEEP_SSH: 状態 DB のある
ホストへの接続コマンド、SETTLE_SWEEP_EXEC: そのホスト上で
状態 DB を読む実行コマンドの前置き、SETTLE_SWEEP_DB: DB の
パス、SETTLE_SWEEP_BRIDGE_CLI: 基盤 CLI のパス、
SETTLE_SWEEP_LOG: 実行ログの出力先）。

終了コード: 閉じられるものを全部閉じられたら（または対象が
無ければ）0。閉じられるはずのものが閉じられなかったら 3 で、
詳細を標準出力に出す（呼び出し側の定例ジョブが異常時だけ
報告する形を想定）。
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

SSH = os.environ.get("SETTLE_SWEEP_SSH", "ssh-host")
EXEC = os.environ.get("SETTLE_SWEEP_EXEC", "docker exec <container>")
DB = os.environ.get("SETTLE_SWEEP_DB", "/path/to/state.sqlite")
BRIDGES = os.environ.get("SETTLE_SWEEP_BRIDGE_CLI", "bridge-cli")
LOG = os.environ.get("SETTLE_SWEEP_LOG", "./settle-sweep-log.jsonl")
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAX_SETTLE = 50

ENUM_CODE = r"""
import sqlite3, json
c = sqlite3.connect('file:' + DB_PATH + '?mode=ro', uri=True)
out = []
for tid, payload in c.execute('select thread_id, payload_json from threads where deleted_at is null'):
    d = json.loads(payload)
    if d.get('settledAt') is None and d.get('archivedAt') is None:
        r = c.execute('select status from runs where thread_id=? order by ordinal desc limit 1', (tid,)).fetchone()
        out.append({'id': tid, 'status': r[0] if r else 'norun'})
print(json.dumps(out))
"""


def enumerate_unsettled():
    # Base64 keeps the multi-line code intact through ssh + shell quoting.
    # DB のパスは実行先では読めないため、送る前にコードへ埋め込む。
    import base64
    code = f"DB_PATH = {DB!r}\n" + ENUM_CODE
    b64 = base64.b64encode(code.encode()).decode()
    cmd = (f"{EXEC} python3 -c "
           f"\"import base64;exec(base64.b64decode('{b64}'))\"")
    r = subprocess.run([SSH, cmd], capture_output=True, text=True,
                       timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"enumerate failed: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def bridges(*args):
    r = subprocess.run(["python3", BRIDGES, *args], capture_output=True,
                       text=True, timeout=360)
    return r.returncode, r.stdout, r.stderr


def main():
    now = datetime.now(timezone.utc).isoformat()
    record = {"at": now, "found": 0, "settled": [], "blocked": [],
              "skipped_id_format": 0, "errors": []}
    try:
        threads = enumerate_unsettled()
    except Exception as e:  # enumeration failure is an anomaly to report
        record["errors"].append(str(e))
        _log(record)
        print(f"settle_sweep: enumeration failed: {e}")
        return 3
    record["found"] = len(threads)
    candidates = []
    for t in threads:
        if t["status"] != "completed":
            continue
        if not UUID_RE.match(t["id"]):
            record["skipped_id_format"] += 1
            continue
        candidates.append(t["id"])
    for i in range(0, len(candidates), 50):
        batch = candidates[i:i + 50]
        rc, out, err = bridges("t3", "settle-check", *batch)
        if rc != 0:
            record["errors"].append(
                f"settle-check failed: {(err or out).strip()[:200]}")
            continue
        for item in json.loads(out)["results"]:
            blocked = (item.get("has_open_pr")
                       or item.get("has_unfinished_subagents")
                       or item.get("has_unresolved_requests")
                       or item.get("auto_settle_disabled")
                       or item.get("pinned"))
            if blocked or not item.get("exists"):
                record["blocked"].append(item["thread_id"])
                continue
            if len(record["settled"]) >= MAX_SETTLE:
                record["errors"].append("settle cap reached")
                break
            rc, out, err = bridges("t3", "settle", item["thread_id"])
            if rc == 0 and '"ok": true' in out:
                record["settled"].append(item["thread_id"])
            else:
                record["errors"].append(
                    f"settle {item['thread_id'][:8]}: "
                    f"{(err or out).strip()[:200]}")
    _log(record)
    if record["errors"]:
        print("settle_sweep anomaly: "
              f"found={record['found']} settled={len(record['settled'])} "
              f"blocked={len(record['blocked'])} "
              f"errors={record['errors']}")
        return 3
    return 0


def _log(record):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.exit(main())
