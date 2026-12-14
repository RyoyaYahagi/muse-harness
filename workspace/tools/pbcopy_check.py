#!/usr/bin/env python3
"""Check that a request to paste terminal output ships in finished form.

The convention, and why it exists:

When you ask someone to run a command in their terminal and paste the
output back to you, hand them the command in its complete, final form,
including the step that copies the output to the clipboard, e.g.:

    some-command | pbcopy        # macOS
    some-command | xclip -selection clipboard   # Linux (one example)

Asking for a paste-back while leaving the copy step to the reader makes
the reader edit the command by hand. Every hand edit is a chance to
break quoting, drop a flag, or copy the wrong thing, and the failure
shows up only after a round trip. A finished form keeps the reader's
part to two actions -- run it, paste the result -- which is the whole
point of asking mechanically instead of interactively.

This checker enforces that convention mechanically before a draft is
sent, because the omission is easy to make and hard to notice by eye.

Usage:
  pbcopy_check.py --draft draft.txt [--clipboard-cmd pbcopy]

Rules:
- Only fenced code blocks (```...```) that look like shell commands
  are checked. A block passes if it mentions the clipboard command.
- A block containing the marker line "# clipboard: not-needed" is
  exempt, because some commands are run-only (their effect matters,
  not their output) and forcing a copy step onto them would be noise.
- Inline code spans are not checked, because they are usually mentions
  of a command rather than a request to run it.

Limits: whether a draft is a paste-back request at all is a human
judgement; this tool only checks drafts that are passed to it.
"""
import argparse
import re
import sys

COMMAND_STARTERS = {
    "ls", "cd", "defaults", "pgrep", "pkill", "git", "open", "cat",
    "grep", "egrep", "find", "ps", "kill", "killall", "log", "mdls",
    "plutil", "python3", "curl", "ssh", "sudo", "chmod", "cp", "mv",
    "rm", "mkdir", "touch", "head", "tail", "pbcopy", "pbpaste",
    "xclip", "wl-copy", "clip", "osascript", "launchctl", "brew",
    "which", "echo", "printf", "systemctl", "journalctl", "docker",
}

ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
FENCE_RE = re.compile(r"^```")
EXEMPT_MARKER = "clipboard: not-needed"


def is_command_line(line: str) -> bool:
    s = line.strip()
    if not s or s.startswith("#"):
        return False
    s = s.lstrip("$ ").strip()
    if not s:
        return False
    if s.startswith(("{", "/", "~/", "$(", '"')):
        return True
    if ASSIGN_RE.match(s):
        return True
    first = re.split(r"[\s;|&]+", s, maxsplit=1)[0]
    return first in COMMAND_STARTERS


def extract_blocks(text: str):
    blocks = []
    in_block = False
    start = 0
    buf: list[str] = []
    for i, line in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(line.strip()):
            if in_block:
                blocks.append((start, buf))
                in_block = False
                buf = []
            else:
                in_block = True
                start = i
                buf = []
            continue
        if in_block:
            buf.append(line)
    return blocks


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Check paste-back requests are in finished form")
    ap.add_argument("--draft", required=True, help="draft file to check")
    ap.add_argument("--clipboard-cmd", default="pbcopy",
                    help="clipboard command that must appear (default: pbcopy)")
    args = ap.parse_args()

    with open(args.draft, encoding="utf-8") as f:
        text = f.read()

    violations = []
    for start, lines in extract_blocks(text):
        if any(EXEMPT_MARKER in ln for ln in lines):
            continue
        if not any(is_command_line(ln) for ln in lines):
            continue
        if any(args.clipboard_cmd in ln for ln in lines):
            continue
        violations.append((start, lines))

    if violations:
        print(f"NG: {len(violations)} command block(s) without "
              f"'{args.clipboard_cmd}'")
        for start, lines in violations:
            preview = next((ln.strip() for ln in lines if is_command_line(ln)), "")
            print(f"  - block starting at line {start}: {preview[:80]}")
        return 1
    print("OK: every command block includes the clipboard step "
          "(or no block was in scope)")
    return 0


if __name__ == "__main__":
    from check_ledger import finish
    sys.exit(finish("pbcopy_check", main()))
