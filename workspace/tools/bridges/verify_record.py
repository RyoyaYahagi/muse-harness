#!/usr/bin/env python3
"""verify_record.py — GitHub 検証結果の共有台帳。

使い方:
  python3 verify_record.py put <owner> <repo> <pr> <head> <kind> <result> [source]
  python3 verify_record.py get <owner> <repo> <pr> <head> <kind>
  python3 verify_record.py list

検証は「同じ head に対して1回だけ」を原則とし、結果をここに残して
後のワーカーが使い回す。CI の結果は head が同じ限り変わらない。
保存先: ~/hooks/state/verify-records.json
"""
import json
import os
import sys
from datetime import datetime, timezone

PATH = os.path.expanduser("~/hooks/state/verify-records.json")


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load():
    if os.path.exists(PATH):
        return json.load(open(PATH, encoding="utf-8"))
    return {"records": {}}


def save(d):
    tmp = PATH + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, PATH)


def key(owner, repo, pr, head, kind):
    return f"{owner}/{repo}#{pr}@{head}:{kind}"


def main():
    cmd = sys.argv[1]
    d = load()
    if cmd == "put":
        owner, repo, pr, head, kind, result = sys.argv[2:8]
        source = sys.argv[8] if len(sys.argv) > 8 else ""
        d["records"][key(owner, repo, pr, head, kind)] = {
            "result": result, "recorded_at": now(), "source": source}
        save(d)
        print(f"recorded {key(owner, repo, pr, head, kind)}")
    elif cmd == "get":
        owner, repo, pr, head, kind = sys.argv[2:7]
        rec = d["records"].get(key(owner, repo, pr, head, kind))
        if rec is None:
            print("no record")
            return 1
        print(json.dumps(rec, ensure_ascii=False))
        return 0
    elif cmd == "list":
        for k, v in sorted(d["records"].items()):
            print(f"{k}  {v['result']}  ({v['recorded_at']}, {v['source']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
