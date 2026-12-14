#!/usr/bin/env python3
"""ci_terminal_ack.py — ack ledger for the CI terminal watcher.

The ci-terminal-watch hook wakes the pipeline window when a PR head's CI
reaches a terminal state, and keeps re-waking until the window acks here.
On ack, the (head, kind=ci) verification is also recorded in the
verify-once ledger.

Usage:
  ci_terminal_ack.py ack <owner/repo> <pr-number> <head-sha> [result]
  ci_terminal_ack.py list

`result` (success|failure) is recorded in the verify-once ledger when
given.
"""
import json, os, subprocess, sys
from datetime import datetime, timezone

LEDGER = os.path.expanduser("~/hooks/state/ci-terminal-ledger.json")
VERIFY_RECORD = os.path.expanduser(
    "~/workspace/tools/bridges/verify_record.py")


def load():
    if os.path.exists(LEDGER):
        with open(LEDGER) as f:
            return json.load(f)
    return {"acked": {}}


def save(d):
    tmp = LEDGER + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LEDGER)


def key_of(repo, pr, head):
    return f"{repo}#{pr}@{head[:12]}"


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        d = load()
        for k, v in sorted(d["acked"].items()):
            print(f"{k}  acked_at={v.get('acked_at')}")
        return 0
    if len(sys.argv) in (5, 6) and sys.argv[1] == "ack":
        repo, pr, head = sys.argv[2], sys.argv[3], sys.argv[4]
        result = sys.argv[5] if len(sys.argv) == 6 else None
        key = key_of(repo, pr, head)
        d = load()
        d["acked"][key] = {
            "acked_at": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ")}
        save(d)
        print(f"acked {key}")
        # verify-once: record the CI verification for this head
        if result:
            owner, name = repo.split("/", 1)
            try:
                subprocess.run(
                    ["python3", VERIFY_RECORD, "put", owner, name,
                     pr, head, "ci", result, "ci-terminal-watch"],
                    capture_output=True, text=True, timeout=30)
            except Exception as e:
                print(f"verify_record failed (ack kept): {e}",
                      file=sys.stderr)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
