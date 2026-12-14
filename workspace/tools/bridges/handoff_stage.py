#!/usr/bin/env python3
"""Stage data files on Host for T3 agents, with manifest + TTL cleanup.

Usage:
  handoff_stage.py put <label> <file> [<file> ...]
  handoff_stage.py list
  handoff_stage.py clean [--apply]

Remote layout: ~/muse-handoff/<YYYYMMDD>-<label>/ with manifest.json
(created, expires=+14d, files with sha256). `put` transfers via the
Host SSH lane and verifies sha256 remotely. `clean` only lists
expired sets unless --apply is given.
"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

SSH = os.environ.get("HOST_SSH_HELPER", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "host-ssh", "ssh-host.sh"))
REMOTE_ROOT = "muse-handoff"
TTL_DAYS = 14
JST = timezone(timedelta(hours=9))


def ssh(cmd, stdin_file=None):
    kw = {}
    if stdin_file is not None:
        kw["stdin"] = open(stdin_file, "rb")
    r = subprocess.run([SSH, cmd], capture_output=True, **kw)
    if r.returncode != 0:
        raise SystemExit(f"ssh failed: {r.stderr.decode(errors='replace')[:400]}")
    return r.stdout.decode(errors="replace")


def sha256_local(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_put(label, files):
    now = datetime.now(JST)
    dirname = f"{now.strftime('%Y%m%d')}-{label}"
    remote_dir = f"~/{REMOTE_ROOT}/{dirname}"
    ssh(f"mkdir -p {remote_dir}")
    entries = []
    for path in files:
        name = path.rstrip("/").split("/")[-1]
        digest = sha256_local(path)
        ssh(f"cat > {remote_dir}/{name}", stdin_file=path)
        remote_digest = ssh(f"sha256sum {remote_dir}/{name}").split()[0]
        if remote_digest != digest:
            raise SystemExit(f"sha256 mismatch for {name}: {remote_digest} != {digest}")
        entries.append({"name": name, "sha256": digest})
        print(f"staged {name} sha256={digest[:12]}...")
    manifest = {
        "label": label,
        "created": now.isoformat(),
        "expires": (now + timedelta(days=TTL_DAYS)).isoformat(),
        "files": entries,
    }
    payload = json.dumps(manifest, ensure_ascii=False, indent=1)
    r = subprocess.run([SSH, f"cat > {remote_dir}/manifest.json"],
                       input=payload.encode(), capture_output=True)
    if r.returncode != 0:
        raise SystemExit("manifest write failed")
    print(f"dir: {remote_dir}  expires: {manifest['expires'][:10]}")


def read_manifests():
    out = ssh(f"for d in ~/{REMOTE_ROOT}/*/; do [ -f \"$d/manifest.json\" ] && echo \"== $d\" && cat \"$d/manifest.json\"; done 2>/dev/null || true")
    sets = []
    current = None
    buf = []
    for line in out.splitlines():
        if line.startswith("== "):
            if current:
                sets.append((current, json.loads("".join(buf))))
            current, buf = line[3:].strip(), []
        elif current:
            buf.append(line)
    if current and buf:
        sets.append((current, json.loads("".join(buf))))
    return sets


def cmd_list():
    sets = read_manifests()
    if not sets:
        print("no staged sets")
        return
    now = datetime.now(JST)
    for path, m in sets:
        exp = datetime.fromisoformat(m["expires"])
        state = "EXPIRED" if exp < now else f"expires {exp.strftime('%Y-%m-%d')}"
        names = ", ".join(f["name"] for f in m["files"])
        print(f"{path}  created {m['created'][:10]}  {state}  files: {names}")


def cmd_clean(apply):
    now = datetime.now(JST)
    expired = [(p, m) for p, m in read_manifests()
               if datetime.fromisoformat(m["expires"]) < now]
    if not expired:
        print("no expired sets")
        return
    for path, m in expired:
        print(f"expired: {path} (created {m['created'][:10]}, expires {m['expires'][:10]})")
        if apply:
            ssh(f"rm -rf {path}")
            print("  removed")
    if not apply:
        print("dry-run: pass --apply to remove")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == "put" and len(args) >= 3:
        cmd_put(args[1], args[2:])
    elif args[0] == "list":
        cmd_list()
    elif args[0] == "clean":
        cmd_clean("--apply" in args)
    else:
        raise SystemExit(__doc__)
