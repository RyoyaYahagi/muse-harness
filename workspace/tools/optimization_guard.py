#!/usr/bin/env python3
"""Optimization-state guard (deterministic, warn-only).

Keeps the 2000-01-01 Muse optimization from rebounding
(web-<provider-b>/<strong-model> maintenance proposal, priorities 1-4, adopted
2000-01-01). No hard blocks, no auto-deletion: detection and
candidate listing only.

Modes:
  check   -> {"problems": [...]} for the health check (6h hook).
             Threshold breaches (2-stage), TTL expiry, hook
             definitions missing from the TTL ledger, one-shot
             hooks outside the dispatcher without a TTL entry,
             weekly pure-growth breaches, MEMORY.md oversized
             items (>1,500B per bullet) and deprecated-word
             residue (terms whose premise is gone: cancelled
             OTHER_MODEL/<other-model>/<other-model>/other-model routes, the discontinued
             協働の振り返り and <app>). Warn-only: a hit can
             still be a legitimate one-line tombstone fact.
  weekly  -> markdown summary for the weekly memory audit:
             sizes, deltas, thresholds, TTL expiring soon,
             kokoroe (心得) ratio. Silence is normal: the audit
             reports only when something here breaches.
  monthly -> markdown candidate list for the monthly shelf-check
             (rides on the weekly audit in the first week of the
             month): hooks with no wake in 30 days, disabled hooks,
             TTL expired/expiring, largest AGENTS sections,
             kokoroe lines for sorting. Reduction is proposed as
             diff candidates by the agent; archiving (archive/)
             is the default, never auto-deletion.

TTL ledger: ~/workspace/tools/ttl-ledger.json
  entries: {id, kind: hook|cron|rule, permanent: true}
        or {id, kind, expires: "YYYY-MM-DD", created: "YYYY-MM-DD"}
  plus llm_gate: "script-first" | "llm-essential: <reason>"
  (required for entries created on/after 2000-01-01; new cron/hook
  must judge by script first and wake the LLM only on diff/anomaly,
  or record why the LLM itself is the work).

State: ~/hooks/state/optimization-guard.json
  daily size snapshots (for weekly pure-growth) and the MEMORY.md
  ratchet ceiling (starts the configured ceiling, only ever moves down).

Budgets (2000-01-01, strong_model consultation letter 2, adopted by the
user): the BUDGET_* constants below wire the example maintenance
design into check(): manual core group vs auto-generated pair kept
in separate frames, per-file Soft/Hard for MEMORY/AGENTS/TOOLS,
MEMORY item count and per-item Soft/Hard, the on-demand
execution cards at baseline +10%/+20%, enabled-hook count, and the
injection total (metric 消費3). The MEMORY ratchet ceiling start
drops to the configured Soft line. Cron counts cannot be read
by this script (no scheduler access); the CRON_BUDGET_* constants
are the canon values the weekly audit checks against cron.list.

Test overrides: OPT_GUARD_HOME / OPT_GUARD_STATE / OPT_GUARD_TTL /
OPT_GUARD_TODAY (YYYY-MM-DD).
"""

import json
import math
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

HOME = os.environ.get("OPT_GUARD_HOME", os.path.expanduser("~"))
STATE_PATH = os.environ.get(
    "OPT_GUARD_STATE", os.path.join(HOME, "hooks/state/optimization-guard.json"))
TTL_PATH = os.environ.get(
    "OPT_GUARD_TTL", os.path.join(HOME, "workspace/tools/ttl-ledger.json"))

KB = 1000
# (label, relpath, warn_bytes, action_bytes, weekly_growth_warn or None)
# Example targets: set paths and thresholds for your environment.
SIZE_TARGETS = [
    ("AGENTS.md", "AGENTS.md", 40_000, 45_000, 1 * KB),
    ("MEMORY.md", "MEMORY.md", None, 70 * KB, 1_500),
]
MEMORY_CEILING_START = 50 * KB
MEMORY_ITEM_WARN = 1200  # legacy alias: per-item Hard line
MEMORY_ITEM_SOFT = 800   # per-item Soft line (example budget)
MEMORY_ITEM_HARD = 1200  # per-item Hard line (example budget)
MEMORY_ITEMS_SOFT = 100
MEMORY_ITEMS_HARD = 120

# --- Letter-2 budgets (2000-01-01) -------------------------------------
# Manual core group: the hand-edited always-injected files.
# Example baseline size (2000-01-01 design); Soft +4% / Hard +8.5%.
# Example core group: the hand-edited always-injected files.
CORE_GROUP_FILES = [
    "AGENTS.md", "MEMORY.md",
]
CORE_GROUP_SOFT, CORE_GROUP_HARD = 100_000, 110_000
# Auto-generated pair: never hand-edited; expansion detection only.
# Example auto-generated files: expansion detection only.
AUTO_GEN_FILES = [
    "INDEX.md",
]
AUTO_GEN_SOFT, AUTO_GEN_HARD = 50_000, 60_000
# On-demand execution cards: design baselines +10% (Soft) / +20% (Hard),
# rounded to the KB values printed in the design table.
# Example on-demand cards with Soft/Hard byte budgets.
CARD_BUDGETS = [
    ("example-card.md", "workspace/example-card.md", 30_000, 36_000),
]
# Injection total (metric 消費3 of the example measurement design).
INJECTION_SOFT, INJECTION_HARD = 150_000, 160_000
# Enabled-hook count budget (definitions with enabled=true).
HOOK_ENABLED_SOFT, HOOK_ENABLED_HARD = 10, 12
# Cron count canon (checked by the weekly audit against cron.list;
# this script cannot read the scheduler). Recurring crons are
# zero-sum: one in, one out.
CRON_RECURRING_SOFT = 20
CRON_NONSYSTEM_HARD = 30
# Deprecated words: routes/practices whose premise is gone (cancelled
# or discontinued). "<other-model>" bare is matched as a standalone token only,
# and not when it is part of other_model / other_model (reported as those).
DEPRECATED_PATTERNS = [
    ("other_model", re.compile(r"other_model")),
    ("other_model", re.compile(r"other_model")),
    ("<other-model>", re.compile(r"(?<![A-Za-z0-9])<other-model>(?![A-Za-z0-9])")),
    ("<other-model>", re.compile(r"<other-model>")),
    ("other-model", re.compile(r"(?<![A-Za-z0-9])other-model(?![A-Za-z0-9])")),
    ("協働の振り返り", re.compile(r"協働の振り返り")),
    ("<app>", re.compile(r"<app>")),
]
COUNT_WARN, COUNT_ACTION = 25, 30
LLM_GATE_REQUIRED_FROM = date.fromisoformat(os.environ.get("OPT_GUARD_LLM_GATE_FROM", "2000-01-01"))


def today():
    override = os.environ.get("OPT_GUARD_TODAY")
    return (date.fromisoformat(override) if override
            else datetime.now(timezone(timedelta(hours=9))).date())


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = f"{STATE_PATH}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_PATH)


def sizes():
    out = {}
    for label, rel, _w, _a, _g in SIZE_TARGETS:
        path = os.path.join(HOME, rel)
        out[label] = os.path.getsize(path) if os.path.exists(path) else None
    return out


def hook_inventory():
    defs_dir = os.path.join(HOME, "hooks/definitions")
    scripts_dir = os.path.join(HOME, "hooks/scripts")
    defs = sorted(f[:-5] for f in os.listdir(defs_dir)
                  if f.endswith(".json")) if os.path.isdir(defs_dir) else []
    scripts = sorted(f for f in os.listdir(scripts_dir)
                     if f.endswith(".sh")) if os.path.isdir(scripts_dir) else []
    return defs, scripts


def file_size(rel):
    path = os.path.join(HOME, rel)
    return os.path.getsize(path) if os.path.exists(path) else None


def enabled_hook_count():
    defs_dir = os.path.join(HOME, "hooks/definitions")
    if not os.path.isdir(defs_dir):
        return None
    count = 0
    for name in os.listdir(defs_dir):
        if not name.endswith(".json"):
            continue
        definition = load_json(os.path.join(defs_dir, name), {})
        if isinstance(definition, dict) and definition.get("enabled"):
            count += 1
    return count


def budget_checks():
    """Letter-2 budget frames. Returns (problems, snapshot dict).
    Soft breaches are 注意 (recorded), Hard breaches are 要削減."""
    problems = []
    snap = {}

    def frame(label, total, soft, hard, note=""):
        snap[label] = total
        if total is None:
            problems.append(f"最適化ガード: {label} の対象ファイルがない")
        elif total > hard:
            problems.append(
                f"最適化ガード要削減: {label} {total:,}B が Hard {hard:,}B 超過{note}")
        elif total > soft:
            problems.append(
                f"最適化ガード注意: {label} {total:,}B が Soft {soft:,}B 超過{note}")

    core = [file_size(rel) for rel in CORE_GROUP_FILES]
    frame("手動管理コア群（9ファイル計）",
          None if any(s is None for s in core) else sum(core),
          CORE_GROUP_SOFT, CORE_GROUP_HARD)
    auto = [file_size(rel) for rel in AUTO_GEN_FILES]
    frame("自動生成2ファイル計",
          None if any(s is None for s in auto) else sum(auto),
          AUTO_GEN_SOFT, AUTO_GEN_HARD,
          note="（手編集対象でなく異常膨張の検知のみ）")
    for label, rel, soft, hard in CARD_BUDGETS:
        frame(f"実行カード {label}", file_size(rel), soft, hard)
    injected = core + auto
    frame("常時注入11ファイル計",
          None if any(s is None for s in injected) else sum(injected),
          INJECTION_SOFT, INJECTION_HARD)
    snap["MEMORY項目数"] = len(memory_items())
    if snap["MEMORY項目数"] > MEMORY_ITEMS_HARD:
        problems.append(
            f"最適化ガード要削減: MEMORY.md {snap['MEMORY項目数']}項目が"
            f" Hard {MEMORY_ITEMS_HARD}項目超過")
    elif snap["MEMORY項目数"] > MEMORY_ITEMS_SOFT:
        problems.append(
            f"最適化ガード注意: MEMORY.md {snap['MEMORY項目数']}項目が"
            f" Soft {MEMORY_ITEMS_SOFT}項目超過")
    enabled = enabled_hook_count()
    snap["有効フック数"] = enabled
    if enabled is not None:
        if enabled > HOOK_ENABLED_HARD:
            problems.append(
                f"最適化ガード要削減: 有効フック {enabled}件が"
                f" Hard {HOOK_ENABLED_HARD}件超過")
        elif enabled > HOOK_ENABLED_SOFT:
            problems.append(
                f"最適化ガード注意: 有効フック {enabled}件が"
                f" Soft {HOOK_ENABLED_SOFT}件超過")
    return problems, snap


def ttl_entries():
    data = load_json(TTL_PATH, None)
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return None
    return data["entries"]


def ratchet_ceiling(state, memory_size):
    """MEMORY ceiling: starts the configured ceiling, follows reductions down, never up."""
    ceiling = state.get("memory_ceiling", MEMORY_CEILING_START)
    if memory_size is not None:
        lowered = math.ceil(memory_size / (5 * KB)) * 5 * KB
        ceiling = min(ceiling, max(lowered, memory_size))
    state["memory_ceiling"] = ceiling
    return ceiling


def record_snapshot(state, cur_sizes, day):
    snaps = state.setdefault("daily_sizes", {})
    snaps[day.isoformat()] = {k: v for k, v in cur_sizes.items() if v is not None}
    cutoff = (day - timedelta(days=60)).isoformat()
    for key in [k for k in snaps if k < cutoff]:
        del snaps[key]


def weekly_growth(state, label, current, day):
    """Growth vs the snapshot closest to 7 days ago (>=5 days old)."""
    if current is None:
        return None
    best = None
    for key, snap in state.get("daily_sizes", {}).items():
        try:
            snap_day = date.fromisoformat(key)
        except ValueError:
            continue
        age = (day - snap_day).days
        if age >= 5 and label in snap:
            if best is None or abs(age - 7) < abs(best[0] - 7):
                best = (age, snap[label])
    if best is None:
        return None
    return current - best[1]


def memory_items():
    """MEMORY.md bullet items: (start_line, text) per '- ' bullet,
    continuation lines included."""
    path = os.path.join(HOME, "MEMORY.md")
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    items, cur = [], None
    for no, ln in enumerate(lines, 1):
        if ln.startswith("- "):
            if cur:
                items.append(cur)
            cur = [no, [ln]]
        elif cur is not None:
            cur[1].append(ln)
    if cur:
        items.append(cur)
    return [(no, "\n".join(chunk)) for no, chunk in items]


def oversized_memory_items(limit=MEMORY_ITEM_WARN):
    """MEMORY.md items over the per-item byte limit, largest first."""
    out = []
    for no, text in memory_items():
        size = len(text.encode())
        if size > limit:
            out.append((no, size, text.splitlines()[0]))
    return sorted(out, key=lambda x: -x[1])


def deprecated_word_hits():
    """Deprecated-word hits in MEMORY.md: (line_no, word).
    One entry per (line, word); '<other-model>' hits inside other_model/other_model
    are attributed to the longer token only."""
    path = os.path.join(HOME, "MEMORY.md")
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    hits = []
    for no, ln in enumerate(lines, 1):
        for word, pat in DEPRECATED_PATTERNS:
            if word == "<other-model>":
                ln2 = ln.replace("other_model", "").replace("other_model", "")
                found = pat.search(ln2)
            else:
                found = pat.search(ln)
            if found:
                hits.append((no, word))
    return hits


def kokoroe_stats():
    """心得 ratio: bullet lines mentioning 心得 / all bullet lines."""
    path = os.path.join(HOME, "AGENTS.md")
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return 0, 0, []
    bullets = [ln for ln in lines if ln.lstrip().startswith("- ")]
    kokoroe = [ln.strip() for ln in bullets if "心得" in ln]
    return len(kokoroe), len(bullets), kokoroe


def check(record=True):
    problems = []
    day = today()
    state = load_json(STATE_PATH, {})
    cur = sizes()
    ceiling = ratchet_ceiling(state, cur.get("MEMORY.md"))

    for label, _rel, warn, action, growth_warn in SIZE_TARGETS:
        size = cur.get(label)
        if size is None:
            problems.append(f"最適化ガード: {label} がない")
            continue
        warn_at = ceiling if label == "MEMORY.md" else warn
        action_at = min(action, ceiling + 10 * KB) if label == "MEMORY.md" else action
        if size > action_at:
            problems.append(
                f"最適化ガード要削減: {label} {size:,}B が要削減線 {action_at:,}B 超過"
                "（容量バジェット: 足すなら同等量を削るかオンデマンド参照へ逃がす）")
        elif size > warn_at:
            problems.append(
                f"最適化ガード注意: {label} {size:,}B が注意線 {warn_at:,}B 超過")
        if growth_warn:
            growth = weekly_growth(state, label, size, day)
            if growth is not None and growth > growth_warn:
                problems.append(
                    f"最適化ガード注意: {label} の週次純増 +{growth:,}B"
                    f"（通知線 +{growth_warn:,}B）")

    over = oversized_memory_items()
    if over:
        top = "、".join(f"L{no} {size:,}B" for no, size, _t in over[:10])
        problems.append(
            f"最適化ガード注意: MEMORY.md の肥大項目（単項目 Hard"
            f" {MEMORY_ITEM_HARD:,}B超） {len(over)}件"
            f"（上位: {top}）。"
            "状態＋正本パス1行への圧縮と経緯のアーカイブ退避が S-1 の書き込みルール")
    soft_items = oversized_memory_items(MEMORY_ITEM_SOFT)
    soft_only = [it for it in soft_items if it[1] <= MEMORY_ITEM_HARD]
    if soft_only:
        top = "、".join(f"L{no} {size:,}B" for no, size, _t in soft_only[:10])
        problems.append(
            f"最適化ガード注意: MEMORY.md の単項目 Soft"
            f"（{MEMORY_ITEM_SOFT:,}B超） {len(soft_only)}件（上位: {top}）")
    hits = deprecated_word_hits()
    if hits:
        by_word = {}
        for no, word in hits:
            by_word.setdefault(word, []).append(no)
        detail = "、".join(
            f"{w} {len(ns)}件（L{ns[0]}〜）" for w, ns in by_word.items())
        problems.append(
            f"最適化ガード注意: MEMORY.md に廃止語の残存 {len(hits)}件（{detail}）。"
            "現行ルールとして残っている言及は前提が消えている候補"
            "（事実の一行墓標は残してよい）")

    defs, scripts = hook_inventory()
    for label, count in (("フック定義", len(defs)), ("フックスクリプト", len(scripts))):
        if count > COUNT_ACTION:
            problems.append(f"最適化ガード要削減: {label} {count}件が要削減線 {COUNT_ACTION}件超過")
        elif count > COUNT_WARN:
            problems.append(f"最適化ガード注意: {label} {count}件が注意線 {COUNT_WARN}件超過")

    entries = ttl_entries()
    if entries is None:
        problems.append(f"最適化ガード: TTL台帳が読めない: {TTL_PATH}")
        entries = []
    by_id = {}
    for entry in entries:
        if not isinstance(entry, dict) or "id" not in entry:
            problems.append("最適化ガード: TTL台帳に id のないエントリがある")
            continue
        by_id[entry["id"]] = entry
        expires = entry.get("expires")
        if entry.get("permanent") and expires:
            problems.append(f"最適化ガード: TTL台帳 {entry['id']} が permanent と expires の両方を持つ")
        if not entry.get("permanent") and not expires:
            problems.append(f"最適化ガード: TTL台帳 {entry['id']} に permanent も expires もない")
        if expires:
            try:
                exp_day = date.fromisoformat(expires)
            except ValueError:
                problems.append(f"最適化ガード: TTL台帳 {entry['id']} の expires が日付でない: {expires}")
                continue
            if exp_day < day:
                problems.append(
                    f"最適化ガード: TTL期限切れ {entry['id']}（{expires}）。"
                    "延長理由が無ければ退避（archive/）・無効化の候補")
            elif exp_day <= day + timedelta(days=7):
                problems.append(f"最適化ガード注意: TTL期限が近い {entry['id']}（{expires}）")
        created = entry.get("created")
        if created:
            try:
                created_day = date.fromisoformat(created)
            except ValueError:
                created_day = None
            if (created_day and created_day >= LLM_GATE_REQUIRED_FROM
                    and entry.get("kind") in ("hook", "cron")
                    and not entry.get("llm_gate")):
                problems.append(
                    f"最適化ガード: {entry['id']} に llm_gate がない"
                    "（前段スクリプト判定 script-first か、llm-essential: 理由 を記録）")

    budget_problems, budget_snap = budget_checks()
    problems.extend(budget_problems)

    # Every hook definition must be in the TTL ledger. A one-shot hook
    # outside the dispatcher is exactly the proliferation source, so
    # it additionally needs an expires (not permanent) entry.
    for hook_id in defs:
        entry = by_id.get(hook_id)
        if entry is None:
            problems.append(
                f"最適化ガード: フック {hook_id} がTTL台帳にない"
                "（恒久は permanent、一回限りは expires 14〜30日を登録）")

    if record:
        record_snapshot(state, cur, day)
        snaps = state.setdefault("budget_sizes", {})
        snaps[day.isoformat()] = budget_snap
        cutoff = (day - timedelta(days=60)).isoformat()
        for key in [k for k in snaps if k < cutoff]:
            del snaps[key]
        try:
            save_state(state)
        except OSError as exc:
            problems.append(f"最適化ガード: 状態ファイルが書けない: {exc}")
    return problems


def weekly():
    day = today()
    state = load_json(STATE_PATH, {})
    cur = sizes()
    ceiling = ratchet_ceiling(state, cur.get("MEMORY.md"))
    defs, scripts = hook_inventory()
    k_count, bullet_count, _ = kokoroe_stats()
    lines = [f"## 最適化ガード週次（{day.isoformat()}）", ""]
    for label, _rel, warn, action, _g in SIZE_TARGETS:
        size = cur.get(label)
        warn_at = ceiling if label == "MEMORY.md" else warn
        growth = weekly_growth(state, label, size, day)
        growth_txt = f"、週次純増 {growth:+,}B" if growth is not None else ""
        lines.append(f"- {label}: {size:,}B（注意 {warn_at:,}B / 要削減 {action:,}B{growth_txt}）")
    lines.append(f"- フック定義 {len(defs)}件 / スクリプト {len(scripts)}件"
                 f"（注意 {COUNT_WARN}件 / 要削減 {COUNT_ACTION}件）")
    _bp, budget_snap = budget_checks()
    lines.append(
        "- 予算フレーム（2000-01-01 strong_model 2通目）: "
        f"手動コア群 {budget_snap.get('手動管理コア群（9ファイル計）'):,}B"
        f"（Soft {CORE_GROUP_SOFT:,}B / Hard {CORE_GROUP_HARD:,}B）、"
        f"自動生成2件 {budget_snap.get('自動生成2ファイル計'):,}B"
        f"（Soft {AUTO_GEN_SOFT:,}B / Hard {AUTO_GEN_HARD:,}B）、"
        f"常時注入計 {budget_snap.get('常時注入11ファイル計'):,}B"
        f"（Soft {INJECTION_SOFT:,}B / Hard {INJECTION_HARD:,}B）、"
        f"MEMORY {budget_snap.get('MEMORY項目数')}項目"
        f"（Soft {MEMORY_ITEMS_SOFT} / Hard {MEMORY_ITEMS_HARD}）、"
        f"有効フック {budget_snap.get('有効フック数')}件"
        f"（Soft {HOOK_ENABLED_SOFT} / Hard {HOOK_ENABLED_HARD}）")
    ratio = f"{100 * k_count / bullet_count:.1f}%" if bullet_count else "—"
    lines.append(f"- 心得比率: {k_count}/{bullet_count}行（{ratio}）")
    over = oversized_memory_items()
    lines.append(f"- MEMORY.md 肥大項目（{MEMORY_ITEM_WARN:,}B超）: {len(over)}件")
    for no, size, first in over[:10]:
        lines.append(f"  - L{no} {size:,}B: {first[:80]}")
    hits = deprecated_word_hits()
    lines.append(f"- MEMORY.md 廃止語ヒット: {len(hits)}件")
    for no, word in hits[:20]:
        lines.append(f"  - L{no}: {word}")
    entries = ttl_entries() or []
    soon = [e for e in entries if e.get("expires")
            and day.isoformat() <= e["expires"] <= (day + timedelta(days=14)).isoformat()]
    expired = [e for e in entries if e.get("expires") and e["expires"] < day.isoformat()]
    lines.append(f"- TTL: 期限切れ {len(expired)}件、14日以内に期限 {len(soon)}件")
    for e in expired + soon:
        lines.append(f"  - {e['id']}（{e.get('kind')}、expires {e['expires']}）")
    problems = check(record=False)
    lines.append(f"- ガード警告: {len(problems)}件")
    for p in problems:
        lines.append(f"  - {p}")
    lines.extend(token_weekly_lines(state, day))
    try:
        save_state(state)
    except OSError:
        pass
    lines.append("")
    lines.append("警告ゼロの週は報告しない（沈黙は正常）。")
    return "\n".join(lines)



# --- トークン物差し（週次6要素） -------------------------------------------
# strong_model 最終形（2000-01-01 本人承認）。材料が無い指標は推測で埋めず、
# 「データ不足」と明記して候補化だけに留める。
BRIEFS_DIR = os.path.join(HOME, "workspace/tools/briefs")
BRIEF_OVER_BYTES = 100 * KB  # dispatch 分割が必要になる目安（約100K字）
METRICS_LEDGER_PATH = os.path.join(HOME, "hooks/state/token-metrics-daily.jsonl")
JOURNAL_PATH = os.path.join(HOME, "hooks/state/dispatch-journal.jsonl")
JOB_FLAGS_PATH = os.path.join(HOME, "hooks/state/job-run-flags.jsonl")
REF_LOG_PATH = os.path.join(HOME, "hooks/state/artifact-reference-log.jsonl")
REWORK_KINDS = ("correction-ci", "correction-review")


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return None
    idx = max(0, math.ceil(pct / 100 * len(sorted_vals)) - 1)
    return sorted_vals[idx]


def _dir_total(path):
    total = 0
    if os.path.isdir(path):
        for root, _dirs, files in os.walk(path):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
    return total


def brief_stats(day):
    """直近7日に更新されたブリーフのサイズ分布。"""
    if not os.path.isdir(BRIEFS_DIR):
        return None
    cutoff = (day - timedelta(days=7)).toordinal()
    vals = []
    for f in os.listdir(BRIEFS_DIR):
        path = os.path.join(BRIEFS_DIR, f)
        try:
            st = os.stat(path)
        except OSError:
            continue
        if not os.path.isfile(path):
            continue
        mday = date.fromtimestamp(st.st_mtime).toordinal()
        if mday >= cutoff:
            vals.append(st.st_size)
    if not vals:
        return {"count": 0}
    vals.sort()
    return {"count": len(vals), "median": _percentile(vals, 50),
            "p90": _percentile(vals, 90),
            "over": sum(1 for v in vals if v > BRIEF_OVER_BYTES)}


def rework_stats(day):
    """派遣ジャーナルから直近7日の差し戻し率を系統別に集計する。

    分母は同期間の dispatch intent 件数（完了委譲数の近似）。スレッドの
    系統は create の done 行の instance_id で対応付ける。
    """
    try:
        rows = [json.loads(ln) for ln in
                open(JOURNAL_PATH, encoding="utf-8")
                if ln.strip()]
    except (OSError, ValueError):
        return None
    thread_inst = {}
    for r in rows:
        if r.get("kind") == "done" and r.get("op") is None \
                and r.get("thread_id") and "title" in r:
            thread_inst[r["thread_id"]] = r.get("instance_id")
    since = (day - timedelta(days=7)).isoformat()
    agg = {}
    for r in rows:
        if r.get("kind") != "intent" or r.get("op") != "dispatch":
            continue
        if (r.get("at") or "")[:10] < since:
            continue
        kind = r.get("dispatch_kind") or "unspecified"
        if kind == "unspecified":
            continue
        inst = thread_inst.get(r.get("thread_id")) or "unknown"
        slot = agg.setdefault(inst, {"total": 0, "rework": 0})
        slot["total"] += 1
        if kind in REWORK_KINDS:
            slot["rework"] += 1
    for slot in agg.values():
        slot["rate"] = (slot["rework"] / slot["total"]
                        if slot["total"] else None)
    return agg


def _read_jsonl(path):
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for ln in fh:
                if ln.strip():
                    try:
                        rows.append(json.loads(ln))
                    except ValueError:
                        continue
    except OSError:
        pass
    return rows


def job_flag_stats(day):
    """直近7日の実行フラグから空振り率とワーストジョブを出す。

    空振り = llm_called=true かつ action_taken=false。記録が無い期間は
    None を返し、呼び出し側で「データ不足」と出す（推測で埋めない）。
    """
    rows = [r for r in _read_jsonl(JOB_FLAGS_PATH)
            if (r.get("ts") or "")[:10] >=
            (day - timedelta(days=7)).isoformat()]
    called = [r for r in rows if r.get("llm_called")]
    if not called:
        return None
    empty = [r for r in called if not r.get("action_taken")]
    per_job = {}
    for r in empty:
        per_job[r.get("job") or "?"] = per_job.get(r.get("job") or "?", 0) + 1
    worst = sorted(per_job.items(), key=lambda kv: -kv[1])[:3]
    return {"called": len(called), "empty": len(empty),
            "rate": len(empty) / len(called), "worst": worst}


def ref_candidate_slugs():
    """生成記録はあるが参照記録がゼロの slug を返す。

    記録はエージェント側の生成・参照のみ（ref_log.py）。生成記録自体が
    無い場合は None を返し、呼び出し側で「データ不足」と出す。
    """
    rows = _read_jsonl(REF_LOG_PATH)
    generated = {r.get("slug") for r in rows
                 if r.get("kind") == "generate" and r.get("slug")}
    if not generated:
        return None
    referenced = {r.get("slug") for r in rows
                  if r.get("kind") == "reference" and r.get("slug")}
    return sorted(generated - referenced)


def metrics_ledger_rows():
    rows = []
    try:
        with open(METRICS_LEDGER_PATH, encoding="utf-8") as fh:
            for ln in fh:
                if ln.strip():
                    try:
                        rows.append(json.loads(ln))
                    except ValueError:
                        continue
    except OSError:
        pass
    return rows


def token_weekly_lines(state, day):
    lines = ["", "### トークン物差し週次（<strong-model>最終形）"]
    # 1. 常時層／詳細層の分離計測と常時ロード合算
    cur = sizes()
    warm = _dir_total(os.path.join(HOME, "memory/warm"))
    cold = _dir_total(os.path.join(HOME, "memory/cold"))
    idx_total = 0
    for rel in AUTO_GEN_FILES:
        fp = os.path.join(HOME, rel)
        if os.path.exists(fp):
            idx_total += os.path.getsize(fp)
    always = sum(v for v in (cur.get("AGENTS.md"), cur.get("TOOLS.md"),
                             cur.get("MEMORY.md"), idx_total) if v)
    lines.append(
        f"- 常時ロード合算: {always:,}B（AGENTS {cur.get('AGENTS.md'):,}B"
        f" / TOOLS {cur.get('TOOLS.md'):,}B / MEMORY常時層"
        f" {cur.get('MEMORY.md'):,}B / 索引 {idx_total:,}B）。"
        f"詳細層 Warm {warm:,}B / Cold {cold:,}B はオンデマンド参照")
    # 2. ブリーフサイズ分布
    bs = brief_stats(day)
    if bs is None:
        lines.append("- ブリーフ分布: データ不足（briefs ディレクトリなし）")
    elif bs["count"] == 0:
        lines.append("- ブリーフ分布: 直近7日の更新なし")
    else:
        lines.append(
            f"- ブリーフ分布（直近7日）: {bs['count']}件、中央値"
            f" {bs['median']:,}B、P90 {bs['p90']:,}B、"
            f"{BRIEF_OVER_BYTES:,}B超 {bs['over']}件")
    # 3. 差し戻し率（主系統 vs 代替）
    rw = rework_stats(day)
    if rw is None:
        lines.append("- 差し戻し率: データ不足（派遣ジャーナルが読めない）")
    elif not rw:
        lines.append("- 差し戻し率: 直近7日の派遣記録なし")
    else:
        parts = []
        for inst in ("<provider-a>Agent", "<instance-b>", "unknown"):
            if inst in rw:
                s = rw[inst]
                rate = f"{s['rate']:.0%}" if s["rate"] is not None else "—"
                parts.append(f"{inst} {s['rework']}/{s['total']}（{rate}）")
        lines.append("- 差し戻し率（直近7日）: " + "、".join(parts))
    # 4. 定時ジョブ空振り率（job-run-flags.jsonl、cron_breaker.py flag）
    jf = job_flag_stats(day)
    if jf is None:
        lines.append(
            "- 定時ジョブ空振り率: データ不足（直近7日に llm_called の"
            "記録が無い。flag 組み込み済みジョブの実行が溜まってから"
            "集計する）")
    else:
        worst = "、".join(f"{j} {n}回" for j, n in jf["worst"]) or "なし"
        lines.append(
            f"- 定時ジョブ空振り率（直近7日）: {jf['empty']}/"
            f"{jf['called']}（{jf['rate']:.0%}）、ワースト: {worst}")
    # 5. 要判断リスト（2週連続の期限切れ警告）
    entries = ttl_entries() or []
    expired_ids = sorted(e["id"] for e in entries
                         if e.get("expires")
                         and e["expires"] < day.isoformat())
    streak = state.get("ttl_expired_streak") or {}
    new_streak = {}
    for eid in expired_ids:
        new_streak[eid] = int(streak.get(eid) or 0) + 1
    state["ttl_expired_streak"] = new_streak
    lines.append("")
    lines.append("### 要判断リスト（トークン物差し）")
    persistent = [e for e in expired_ids if new_streak.get(e, 0) >= 2]
    if persistent:
        for eid in persistent:
            lines.append(
                f"- TTL期限切れが2週連続: {eid}"
                "（延長／修正／廃止のいずれかを選ぶこと）")
    else:
        lines.append("- 2週連続の放置警告なし")
    ref_cands = ref_candidate_slugs()
    if ref_cands is None:
        lines.append(
            "- 参照実績ゼロの自動生成物: データ不足（ref_log.py の生成"
            "記録がまだ無い。記録が溜まってから候補を出す）")
    elif ref_cands:
        lines.append(
            "- 参照実績ゼロの自動生成物（候補）: "
            + "、".join(ref_cands)
            + "（生成記録はあるが参照記録ゼロ。棚卸しの判断材料に"
            "すること）")
    else:
        lines.append(
            "- 参照実績ゼロの自動生成物: なし（生成記録のある slug は"
            "すべて参照記録もある）")
    lines.append(
        "  - 注記: 参照実績はエージェント側の記録のみで、利用者の"
        "閲覧は含まない")
    # 6. 末尾枠：枠消化の偏り、shadow 答え合わせ、窓口定性チェック
    rows = metrics_ledger_rows()
    lines.append("")
    lines.append("### 週次サマリ末尾（トークン物差し）")
    if rows:
        last_quota = (rows[-1].get("usage_lane") or {}).get("systems") or {}
        dig = []
        for name in ("<provider-a>", "<instance-b>"):
            used = (last_quota.get(name) or {}).get("period_used_percent")
            dig.append(f"{name} 期間枠 {used}%"
                       if used is not None else f"{name} 期間枠 —")
        lines.append("- 両系統の直近期間枠消化: " + "、".join(dig)
                     + f"（台帳 {rows[-1].get('date')} 時点。"
                     "リセット直前の確定値は週次監査の目視で確認）")
        week_rows = [r for r in rows
                     if (r.get("date") or "") >=
                     (day - timedelta(days=7)).isoformat()]
        shadow_hits = [(r.get("date"), a) for r in week_rows
                       for a in (r.get("shadow_alerts") or [])]
        if shadow_hits:
            lines.append("- shadow_alert 答え合わせ（直近7日）:")
            for dstr, alert in shadow_hits:
                lines.append(f"  - {dstr}: {alert}")
        else:
            lines.append("- shadow_alert 答え合わせ（直近7日）: 発報なし")
    else:
        lines.append("- 両系統の期間枠消化・shadow答え合わせ: データ不足"
                     "（日次台帳 token-metrics-daily.jsonl がまだ無い）")
    lines.append(
        "- 窓口定性チェック: （週次監査で手作業確認：長大チャットの放置、"
        "枠Δ%と機械側ログの体感のズレ）")
    return lines


def _last_wake(hook_id):
    """Last wake outcome time (epoch ms) from the hook log tail."""
    path = os.path.join(HOME, "hooks/logs", f"{hook_id}.jsonl")
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 16777216))
            tail = fh.read().decode("utf-8", "replace")
    except OSError:
        return None, None
    last_any = last_wake = None
    for line in tail.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("dry_run"):
            continue
        started = obj.get("started_at_ms")
        if isinstance(started, (int, float)):
            last_any = started
            if obj.get("outcome") == "wake":
                last_wake = started
    return last_any, last_wake


def monthly():
    day = today()
    now_ms = int((day - date(1970, 1, 1)).total_seconds() * 1000)
    defs, _scripts = hook_inventory()
    lines = [f"## 最適化ガード月次棚卸し候補（{day.isoformat()}）", "",
             "自動削除はしない。削減は差分案で提示し、退避（archive/）を基本とする。", ""]
    lines.append("### 30日間 wake のないフック（死蔵候補）")
    found = False
    for hook_id in defs:
        def_path = os.path.join(HOME, "hooks/definitions", f"{hook_id}.json")
        definition = load_json(def_path, {})
        _any, last_wake = _last_wake(hook_id)
        wake_age_days = None if last_wake is None else (now_ms - last_wake) // 86400000
        if not definition.get("enabled"):
            lines.append(f"- {hook_id}: 無効化済み（退避候補）")
            found = True
        elif last_wake is None or wake_age_days > 30:
            age = "記録なし" if last_wake is None else f"最終wake {wake_age_days}日前"
            lines.append(f"- {hook_id}: {age}（イベント待ちが正常な常設運用かを確認）")
            found = True
    if not found:
        lines.append("- なし")
    lines.append("")
    lines.append("### TTL期限切れ・期限間近")
    entries = ttl_entries() or []
    ttl_lines = [f"- {e['id']}（{e.get('kind')}、expires {e['expires']}）"
                 for e in entries if e.get("expires")
                 and e["expires"] <= (day + timedelta(days=14)).isoformat()]
    lines.extend(ttl_lines or ["- なし"])
    lines.append("")
    lines.append("### AGENTS.md 大きいセクション上位5（削減候補の材料）")
    try:
        with open(os.path.join(HOME, "AGENTS.md"), encoding="utf-8") as fh:
            text = fh.read()
        sections = re.split(r"(?m)^(## .*)$", text)
        sized = []
        for i in range(1, len(sections) - 1, 2):
            sized.append((len((sections[i] + sections[i + 1]).encode()), sections[i][3:]))
        for size, name in sorted(sized, reverse=True)[:5]:
            lines.append(f"- {name}: {size:,}B")
    except OSError:
        lines.append("- AGENTS.md が読めない")
    lines.append("")
    k_count, bullet_count, kokoroe = kokoroe_stats()
    ratio = f"{100 * k_count / bullet_count:.1f}%" if bullet_count else "—"
    lines.append(f"### 心得の仕分け材料（{k_count}/{bullet_count}行、{ratio}）")
    lines.append("違反が起きた心得は機械チェック／様式へ格上げ、問題なかった心得は削除候補。")
    for ln in kokoroe[:20]:
        lines.append(f"- {ln[:120]}")
    lines.append("")
    lines.append("### MEMORY.md 肥大要因")
    lines.append("- memory_size_report.py の見出し別集計で大きい見出し・長大行を確認し、"
                 "古い文脈は Cold（~/memory/cold/）への退避を差分案で提示する。")
    lines.append("- cron の未発火・llm_gate 未分類は cron 一覧と TTL台帳を照合して候補化する"
                 "（このスクリプトはスケジューラ実体を読めない）。")
    return "\n".join(lines)


def main(argv):
    mode = argv[1] if len(argv) > 1 else "check"
    if mode == "check":
        print(json.dumps({"problems": check()}, ensure_ascii=False))
    elif mode == "weekly":
        print(weekly())
    elif mode == "monthly":
        print(monthly())
    else:
        print(f"unknown mode: {mode}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
