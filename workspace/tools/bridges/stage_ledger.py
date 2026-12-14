#!/usr/bin/env python3
"""パイプラインの段（ステージ）台帳：T3 run と run の「間」の停滞を検知するための台帳。

監視フックの台帳（watch-ledger）は run の完了までしか守備範囲がない。PR が作られて
レビューが派遣されるまでの間や、判定が出てからマージまでの間は、どのワーカーも
担当していない「間」になる（2000-01-01 の PR で1.5時間の停滞が実際に起きた）。
この台帳は、その「間」の状態を窓口が登録し、sweep フックが古いエントリを拾って
窓口を起こすためにある。

使い方:
  stage_ledger.py set <owner> <repo> <pr> <stage> [note]   # 段を登録/更新
  stage_ledger.py clear <owner> <repo> <pr>                # 段を閉じる
  stage_ledger.py list                                     # 全件表示
  stage_ledger.py stale <minutes>                          # 閾値より古い段を JSON で出す（sweep 用）

stage の値: awaiting-review（PR 作成報告〜レビュー派遣まで）, awaiting-merge（判定OK〜マージまで）
状態ファイル: ~/hooks/state/stage-ledger.json
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
PATH = os.path.expanduser("~/hooks/state/stage-ledger.json")


def load():
    if os.path.exists(PATH):
        return json.load(open(PATH, encoding="utf-8"))
    return {"entries": []}


def save(d):
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, PATH)


def key_of(owner, repo, pr):
    return f"{owner}/{repo}#{pr}"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    d = load()
    if cmd == "set":
        owner, repo, pr, stage = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
        note = sys.argv[6] if len(sys.argv) > 6 else ""
        k = key_of(owner, repo, pr)
        now = datetime.now(JST).isoformat(timespec="seconds")
        for e in d["entries"]:
            if e["key"] == k:
                e.update({"stage": stage, "note": note, "updated_at": now})
                break
        else:
            d["entries"].append({"key": k, "owner": owner, "repo": repo, "pr": pr,
                                 "stage": stage, "note": note, "updated_at": now})
        save(d)
        print(f"set {k} -> {stage}")
        return 0
    if cmd == "clear":
        k = key_of(sys.argv[2], sys.argv[3], int(sys.argv[4]))
        before = len(d["entries"])
        d["entries"] = [e for e in d["entries"] if e["key"] != k]
        save(d)
        print(f"cleared {k}" if len(d["entries"]) < before else f"not found: {k}")
        return 0
    if cmd == "list":
        for e in d["entries"]:
            print(f'{e["key"]}  {e["stage"]}  since {e["updated_at"]}  {e.get("note", "")}')
        if not d["entries"]:
            print("(empty)")
        return 0
    if cmd == "stale":
        mins = int(sys.argv[2])
        now = datetime.now(JST)
        out = []
        for e in d["entries"]:
            try:
                at = datetime.fromisoformat(e["updated_at"])
            except Exception:
                continue
            age = (now - at).total_seconds()
            if age > mins * 60:
                out.append({**e, "age_min": int(age // 60)})
        print(json.dumps({"stale_stages": out}, ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
