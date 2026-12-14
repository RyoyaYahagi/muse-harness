#!/usr/bin/env python3
"""Coverage check for allowlist-based file collection.

Why this exists: when a collector copies files into a target tree using
an explicit allowlist (a "desired" map of destination path -> source
path), a file can silently fall out of coverage -- the source changes,
the allowlist grows, the copy step is skipped -- and nothing notices
until the backup is needed. This checker compares the desired map with
the actual target tree and reports three kinds of drift:

- missing:     a desired file is absent from the target tree
- stale:       the source is newer than the collected copy
- uncommitted: the target tree is a git working tree with changes
               that were never committed (optional, per target)

Files the collector deliberately skipped (too large, binary, excluded
by policy) must be listed under "skip" in the config, because treating
a deliberate skip as a loss would make the alert meaningless, and
treating a loss as a skip would hide real gaps.

Config (JSON):

  {
    "state_out": "coverage-state.json",
    "targets": [
      {
        "name": "example-collection",
        "target_dir": "/path/to/collected/tree",
        "manifest": "/path/to/desired.json",
        "skip": ["large-video.mp4"],
        "core": ["root/IMPORTANT.md"],
        "drift_threshold": 20,
        "freshness_hours": 36
      }
    ]
  }

"manifest" is a JSON object mapping each destination-relative path to
its source path. "core" names files whose drift alone raises an alert,
because some files matter more than the aggregate count. Thresholds
are per target, because a healthy amount of drift depends on how often
that collection runs.

Usage:
  backup_coverage_check.py --config config.json

Writes the full report as JSON to "state_out" (if configured) and to
stdout. Exit code 2 when any alert fires, else 0.
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args],
                         capture_output=True, text=True)
    return out.stdout.strip()


def load_manifest(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {str(k): Path(str(v)) for k, v in data.items()}


def check_target(target: dict) -> dict:
    repo = Path(target["target_dir"]).expanduser()
    desired = load_manifest(target["manifest"])
    skip = set(target.get("skip", []))
    missing, stale = [], []
    intentional = 0
    for rel, src in desired.items():
        dest = repo / rel
        if not dest.exists():
            if rel in skip:
                intentional += 1
            else:
                missing.append(rel)
        elif src.exists() and src.stat().st_mtime > dest.stat().st_mtime + 2:
            # The small tolerance exists because copy tools and
            # filesystems do not preserve timestamps to the instant;
            # without it, freshly collected files read as stale.
            stale.append(rel)
    has_git = (repo / ".git").is_dir()
    uncommitted = []
    last_commit = ""
    if has_git:
        uncommitted = [ln for ln in git(repo, "status", "--porcelain").splitlines()
                       if ln.strip()]
        last_commit = git(repo, "log", "-1", "--format=%cI")
    return {
        "name": target["name"],
        "has_git": has_git,
        "desired": len(desired),
        "missing": len(missing),
        "stale": len(stale),
        "missing_files": missing[:30],
        "stale_files": stale[:30],
        "intentional_skips": intentional,
        "uncommitted": len(uncommitted),
        "last_commit": last_commit,
    }


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Backup coverage check")
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        config = json.load(f)

    now = datetime.now(timezone.utc)
    results = []
    alerts = []
    for target in config.get("targets", []):
        res = check_target(target)
        results.append(res)
        name = res["name"]
        if res["uncommitted"]:
            alerts.append(f"{name}: {res['uncommitted']} uncommitted change(s)")
        core = set(target.get("core", []))
        core_drift = [f for f in res["stale_files"] + res["missing_files"]
                      if f in core]
        if core_drift:
            alerts.append(f"{name}: core file(s) missing or stale: {core_drift}")
        threshold = target.get("drift_threshold")
        if threshold is not None and res["missing"] + res["stale"] > threshold:
            alerts.append(
                f"{name}: missing + stale = "
                f"{res['missing'] + res['stale']} (threshold {threshold})")
        limit_h = target.get("freshness_hours")
        if limit_h is not None and res["last_commit"]:
            last = datetime.fromisoformat(res["last_commit"])
            if now - last > timedelta(hours=limit_h):
                alerts.append(
                    f"{name}: last commit older than {limit_h}h "
                    f"({res['last_commit']})")

    out = {"checked_at": now.isoformat(timespec="seconds"),
           "targets": results, "alerts": alerts}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if config.get("state_out"):
        Path(config["state_out"]).expanduser().write_text(text, encoding="utf-8")
    print(text)
    return 2 if alerts else 0


if __name__ == "__main__":
    sys.exit(main())
