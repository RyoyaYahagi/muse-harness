#!/usr/bin/env python3
"""Decide whether a change set should trigger a UI/UX review pass.

Why a separate gate: running a full UX review on every change is too
expensive, and running it on none lets visual regressions through. The
compromise is a deterministic trigger with two conditions, both of
which must hold:

1. the repository is on the configured target list, and
2. the diff touches at least one file that can affect what a user sees.

Test infrastructure and documentation are excluded from condition 2,
because changing how the UI is tested, or how it is described, does
not change the UI itself.

The target list is passed in as configuration rather than baked in,
so the same checker serves any set of projects:

  ux_diff_check.py --repo owner/example-app --files changed.txt \
      --targets targets.txt
  git diff --name-only ... | ux_diff_check.py --repo owner/example-app \
      --target owner/example-app --target owner/other-app

--targets reads a plain text file with one repository (owner/name) per
line; blank lines and lines starting with # are ignored. --target can
be repeated instead. When no target list is given at all, the gate
judges on the diff alone and says so in its output.

Exit code: 1 when the review pass should fire, 0 when it should not.
This tool only decides; dispatching the review is the caller's job.
"""
import argparse
import json
import re
import sys

EXCLUDE_PATTERNS = [
    re.compile(r"(^|/)(UITests|Tests|__tests__|test|spec)(/|$)"),
    re.compile(r"\.md$"),
]

UI_PATTERNS = [
    (re.compile(r"(^|/)(Views|View|Screens|Scenes|components|pages)(/|$)"),
     "UI directory"),
    (re.compile(r"(View|Screen|ViewController)\.swift$"), "view file"),
    (re.compile(r"\.(storyboard|xib)$"), "storyboard/xib"),
    (re.compile(r"Assets\.xcassets/"), "asset catalog"),
    (re.compile(r"\.(tsx|jsx|vue|svelte)$"), "screen component"),
    (re.compile(r"\.(css|scss)$"), "style"),
    (re.compile(r"\.html$"), "HTML template"),
]


def classify(path: str):
    for pat in EXCLUDE_PATTERNS:
        if pat.search(path):
            return None
    for pat, label in UI_PATTERNS:
        if pat.search(path):
            return label
    return None


def load_targets(args):
    targets = set(args.target or [])
    if args.targets:
        with open(args.targets, encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if ln and not ln.startswith("#"):
                    targets.add(ln)
    return targets


def main() -> int:
    ap = argparse.ArgumentParser(description="UX review trigger check")
    ap.add_argument("--repo", default="", help="repository (owner/name)")
    ap.add_argument("--files", default="",
                    help="file listing changed paths, one per line "
                         "(default: standard input)")
    ap.add_argument("--targets", default="",
                    help="file listing target repositories, one per line")
    ap.add_argument("--target", action="append",
                    help="target repository (repeatable)")
    ap.add_argument("--json", action="store_true", help="JSON output")
    args = ap.parse_args()

    if args.files:
        with open(args.files, encoding="utf-8") as f:
            paths = [ln.strip() for ln in f if ln.strip()]
    else:
        paths = [ln.strip() for ln in sys.stdin if ln.strip()]

    targets = load_targets(args)
    if not args.repo:
        repo_ok = None
    elif targets:
        repo_ok = args.repo in targets
    else:
        repo_ok = None

    hits = []
    for p in paths:
        label = classify(p)
        if label:
            hits.append({"path": p, "pattern": label})

    reasons = []
    if repo_ok is True:
        reasons.append(f"repository: {args.repo} (target list: included)")
    elif repo_ok is False:
        reasons.append(f"repository: {args.repo} (target list: not included)")
    elif args.repo:
        reasons.append(f"repository: {args.repo} (no target list; diff only)")
    else:
        reasons.append("repository: not specified (diff only)")
    reasons.append(f"UI files: {len(hits)}")

    fire = (repo_ok is not False) and len(hits) > 0

    if args.json:
        print(json.dumps({
            "fire": fire,
            "repo": args.repo,
            "repo_in_targets": repo_ok,
            "ui_files": hits,
            "total_files": len(paths),
        }, ensure_ascii=False, indent=2))
    else:
        print(f"decision: {'FIRE' if fire else 'do not fire'}")
        for r in reasons:
            print(r)
        for h in hits:
            print(f"- {h['path']} (pattern: {h['pattern']})")
    return 1 if fire else 0


if __name__ == "__main__":
    sys.exit(main())
