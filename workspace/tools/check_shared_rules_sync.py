#!/usr/bin/env python3
"""共有ルール6ブロックの機械照合（相談基盤 Stage 4）。

照合対象:
  - ホスト正本 <host-root>/config/agents/AGENTS.md・AGENTS-worker.md の SYNC ブロック本文が
    Stage 1 報告の基準 SHA-256 と一致すること
  - VM 側照合用コピー（BRIEF-PROCEDURES.md §12）の本文が同じ SHA と一致すること
  - 汚染禁止: 共通核 AGENTS.md と AGENTS-consult.md にワーカー専用マーカー・禁止句が無いこと
  - 配線の目視範囲: consult 配線・<host-root>/work 直下の親汚染ファイル不在
exit 0 = 全て OK（UNVERIFIED は落とさない）, exit 1 = FAIL あり
"""
import difflib
import hashlib
import re
import sys
from pathlib import Path

HOME = Path.home()
VM_COPY = HOME / "workspace/tools/bridges/BRIEF-PROCEDURES.md"

sys.path.insert(0, str(HOME / "workspace/tools/bridges"))
import bridges  # noqa: E402

# Stage 1 報告（consult-foundation-stage1-report-2000-01-01）の基準値。
# 決定レコード 2000-01-01-consult-foundation-design 追補2で現行配置が照合基準と確定。
# Published copy: reference hashes are placeholders; fill in
# hashes of your own shared-rule blocks.
REFERENCE = {
    "rule-1a-verify-facts": ("0000000000000000000000000000000000000000000000000000000000000000", "AGENTS.md"),
    "rule-2-safety": ("0000000000000000000000000000000000000000000000000000000000000000", "AGENTS.md"),
    "rule-3-source-of-truth": ("0000000000000000000000000000000000000000000000000000000000000000", "AGENTS.md"),
    "rule-1b-no-doubt-worker": ("0000000000000000000000000000000000000000000000000000000000000000", "AGENTS-worker.md"),
    "rule-4-wait-decision": ("0000000000000000000000000000000000000000000000000000000000000000", "AGENTS-worker.md"),
    "rule-5-worktree": ("0000000000000000000000000000000000000000000000000000000000000000", "AGENTS-worker.md"),
}
WORKER_ONLY = ["rule-1b-no-doubt-worker", "rule-4-wait-decision", "rule-5-worktree"]
FORBIDDEN_PHRASES = ["好み・方針・決定事項は疑わない", "対話相手はいない"]
BLOCK_RE = re.compile(r"<!-- SYNC:([\w-]+) BEGIN -->\n(.*?)<!-- SYNC:\1 END -->", re.S)

results = []  # (status, label, detail)


def fetch(fname: str) -> str | None:
    # 読み口は T3 ブリッジの /config/agents（許可リストつき）だけ。SSH は使わない
    try:
        rep = bridges.call("t3", f"/config/agents/{fname}", timeout=60)
    except BaseException:
        return None
    return rep.get("content") if isinstance(rep, dict) else None


def fetch_wiring() -> dict | None:
    try:
        rep = bridges.call("t3", "/config/wiring", timeout=60)
    except BaseException:
        return None
    return rep if isinstance(rep, dict) else None


def extract(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for m in BLOCK_RE.finditer(text):
        out.setdefault(m.group(1), []).append(m.group(2))
    return out


def sha(body: str) -> str:
    return hashlib.sha256(body.encode()).hexdigest()


def main() -> int:
    canon = {}
    for fname in ("AGENTS.md", "AGENTS-worker.md", "AGENTS-consult.md"):
        text = fetch(fname)
        if text is None:
            results.append(("FAIL", f"fetch {fname}", "ブリッジで取得できなかった"))
        canon[fname] = text

    canon_blocks: dict[str, list[str]] = {}
    for fname in ("AGENTS.md", "AGENTS-worker.md"):
        if canon.get(fname):
            canon_blocks.update(extract(canon[fname]))

    # 1) 正本ブロックの SHA 照合
    for rid, (exp, home_file) in REFERENCE.items():
        bodies = canon_blocks.get(rid, [])
        if len(bodies) != 1:
            results.append(("FAIL", rid, f"{home_file} 内に {len(bodies)} 件（1件でなければならない）"))
            continue
        got = sha(bodies[0])
        if got == exp:
            results.append(("OK", rid, "正本 SHA 一致"))
        else:
            results.append(("FAIL", rid, f"正本 SHA 不一致 got={got[:12]} exp={exp[:12]}"))

    # 2) VM 側コピー（BRIEF-PROCEDURES.md §12）の照合
    vm_blocks = extract(VM_COPY.read_text(encoding="utf-8")) if VM_COPY.exists() else {}
    for rid, (exp, _) in REFERENCE.items():
        bodies = vm_blocks.get(rid, [])
        if len(bodies) != 1:
            results.append(("FAIL", f"VM copy {rid}", f"BRIEF-PROCEDURES.md 内に {len(bodies)} 件"))
            continue
        if sha(bodies[0]) == exp:
            results.append(("OK", f"VM copy {rid}", "SHA 一致"))
        else:
            detail = f"SHA 不一致 got={sha(bodies[0])[:12]} exp={exp[:12]}"
            ref_bodies = canon_blocks.get(rid, [])
            if ref_bodies:
                diff = "\n".join(difflib.unified_diff(
                    ref_bodies[0].splitlines(), bodies[0].splitlines(),
                    fromfile="canon", tofile="vm-copy", lineterm=""))
                detail += "\n" + diff
            results.append(("FAIL", f"VM copy {rid}", detail))

    # 3) 汚染禁止（負の検査）
    for fname in ("AGENTS.md", "AGENTS-consult.md"):
        text = canon.get(fname)
        if text is None:
            continue
        bad = [rid for rid in WORKER_ONLY if f"SYNC:{rid}" in text]
        bad += [p for p in FORBIDDEN_PHRASES if p in text]
        if bad:
            results.append(("FAIL", f"contamination {fname}", f"混入: {bad}"))
        else:
            results.append(("OK", f"contamination {fname}", "ワーカー専用マーカー・禁止句なし"))

    # 4) 配線（ブリッジの /config/wiring がコンテナ経由で見た事実を返す。
    #    取得できないものは UNVERIFIED で落とさない）
    wiring = fetch_wiring()
    if wiring is None:
        results.append(("UNVERIFIED", "wiring", "ブリッジで状態を取得できなかった"))
    else:
        work_top = wiring.get("work_top")
        if work_top is None:
            results.append(("UNVERIFIED", "wiring work-top", "直下の一覧を取得できなかった"))
        else:
            stray = [f for f in work_top if f in ("AGENTS.md", "AGENT-CONFIG.md")]
            if stray:
                results.append(("FAIL", "wiring work-top", f"<host-root>/work 直下に {stray}（親汚染）"))
            else:
                results.append(("OK", "wiring work-top", "直下に AGENTS.md/AGENT-CONFIG.md なし"))
        link = wiring.get("consult_agents_link")
        if link:
            results.append(("OK", "wiring consult AGENTS.md", f"symlink -> {link}"))
        else:
            results.append(("UNVERIFIED", "wiring consult AGENTS.md", "symlink 先を読めなかった"))
        hd = wiring.get("consult_human_direct")
        if isinstance(hd, int) and hd > 0:
            results.append(("OK", "wiring consult AGENT-CONFIG.md", "憲法の埋め込みを確認（HUMAN_DIRECT 含む）"))
        else:
            results.append(("UNVERIFIED", "wiring consult AGENT-CONFIG.md", "埋め込みを確認できなかった（配線の再実行が要る可能性）"))

    fails = 0
    for status, label, detail in results:
        if status == "FAIL":
            fails += 1
        print(f"[{status}] {label}: {detail}")
    print(f"summary: FAIL={fails} total={len(results)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
