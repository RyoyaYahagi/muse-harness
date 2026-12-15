#!/usr/bin/env python3
""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

HOME = Path.home()








_KEYS_PATH = Path(__file__).with_name("env_vault_keys.local.json")


def _load_keys() -> dict:
    if not _KEYS_PATH.is_file():
        raise SystemExit(
            "env_vault_keys.local.json が無いため停止する"
            "（匿名化キー未復元。private-backup 側から戻すこと）")
    return json.loads(_KEYS_PATH.read_text(encoding="utf-8"))


_KEYS = _load_keys()

REPO = Path(os.environ.get("ENV_VAULT_REPO", HOME / "workspace" / "env-vault"))
STATE_PATH = HOME / "hooks" / "state" / "env-vault.json"




REMOTE_URL = _KEYS["remote_url"]
SSH_HELPER = HOME / "workspace" / "tools" / "host-ssh" / "ssh-host.sh"
REMOTE_WORKDIR = "muse-harness-push"


EXPORT_AUTHOR_NAME = "Muse env sync"
EXPORT_AUTHOR_EMAIL = os.environ.get("EXPORT_AUTHOR_EMAIL", "export@users.noreply.github.com")
MAX_FILE_BYTES = 512 * 1024

JST = timezone(timedelta(hours=9))











ROOT_FILES = [


]
DIR_SOURCES = []


_SAFE_CUSTOM_SKILLS = [
    "explain-before-shorten/SKILL.md",


]
_SAFE_TOOLS = [
    "artifact_screen.py",
    "lang_mix_check.py",
    "mathjax/package-lock.json",
    "mathjax/package.json",
    "mathjax/tex2svg.js",
    "numeric_check.py",
    "propernoun_check.py",
    "summary_check.py",
    "ux_composite.py",

    "dataflow_diff_check.py",
    "voice_intent_check.py",

    "profiles/example-benchmark.json",



    "fast_gate.py",
    "test_fast_gate.py",
]


_GENERALIZED_FILES = [




    ("agents-entry.md", "GUIDE.md"),
    ("ttl-ledger.example.json", "workspace/tools/ttl-ledger.example.json"),
    ("environment-optimization.md",
     "workspace/public-docs/environment-optimization.md"),
    ("agents-operating-rules.md", "AGENTS.md"),

    ("brief-craft.md", "workspace/public-docs/brief-craft.md"),
    ("concretization-checklist.md",
     "workspace/public-docs/concretization-checklist.md"),
    ("slide-quality-standard.md",
     "workspace/public-docs/slide-quality-standard.md"),
    ("objective-function-card.md",
     "workspace/public-docs/objective-function-card.md"),
    ("ai-human-judgment.md",
     "workspace/public-docs/ai-human-judgment.md"),
    ("ui-reference-techniques.md",
     "workspace/public-docs/ui-reference-techniques.md"),
    ("knowledge-circulation.md",
     "workspace/public-docs/knowledge-circulation.md"),
    ("consultation-foundation.md",
     "workspace/public-docs/consultation-foundation.md"),

    ("stubs/oracle.md", "workspace/public-docs/stubs/oracle.md"),


    ("stubs/tools.md", "workspace/public-docs/stubs/tools.md"),
    ("stubs/proactive-preferences.md",
     "workspace/public-docs/stubs/proactive-preferences.md"),

    ("stubs/tools.sample.md",
     "workspace/public-docs/stubs/tools.sample.md"),
    ("stubs/proactive-preferences.sample.md",
     "workspace/public-docs/stubs/proactive-preferences.sample.md"),

    ("stubs/oracle.sample.md",
     "workspace/public-docs/stubs/oracle.sample.md"),


    ("tools/check_ledger.py", "workspace/tools/check_ledger.py"),
    ("tools/citation_check.py", "workspace/tools/citation_check.py"),
    ("tools/citation_coverage_check.py",
     "workspace/tools/citation_coverage_check.py"),
    ("tools/citation_link_check.py",
     "workspace/tools/citation_link_check.py"),
    ("tools/okf.py", "workspace/tools/okf.py"),
    ("tools/version_compare_diff.py",
     "workspace/tools/version_compare_diff.py"),

    ("tools/ai_slop_ui_check.py", "workspace/tools/ai_slop_ui_check.py"),
    ("tools/correction_check.py", "workspace/tools/correction_check.py"),
    ("tools/secret_prescan.py", "workspace/tools/secret_prescan.py"),
    ("tools/memory_size_report.py",
     "workspace/tools/memory_size_report.py"),






    ("ui-catalog/catalog.md", "workspace/ui-catalog/catalog.md"),



    ("skills/delegation-dispatch/SKILL.md",
     "workspace/custom-skills/delegation-dispatch/SKILL.md"),
    ("fastpath-delivery.md",
     "workspace/public-docs/fastpath-delivery.md"),

    ("tools/dataflow-kit/README.md",
     "workspace/tools/dataflow-kit/README.md"),
    ("tools/dataflow-kit/checklist.md",
     "workspace/tools/dataflow-kit/checklist.md"),


    ("tools/dataflow-kit/build.py",
     "workspace/tools/dataflow-kit/build.py"),
    ("tools/dataflow-kit/render_png.py",
     "workspace/tools/dataflow-kit/render_png.py"),
    ("tools/dataflow-kit/LICENSE-stack-diagram.txt",
     "workspace/tools/dataflow-kit/LICENSE-stack-diagram.txt"),
    ("tools/dataflow-kit/diagram-extras.css",
     "workspace/tools/dataflow-kit/diagram-extras.css"),
    ("tools/dataflow-kit/template-draft.html",
     "workspace/tools/dataflow-kit/template-draft.html"),
    ("skills/dataflow-diagram/SKILL.md",
     "workspace/custom-skills/dataflow-diagram/SKILL.md"),

    ("skills/frontier-prompt-builder/SKILL.md",
     "workspace/custom-skills/frontier-prompt-builder/SKILL.md"),


    ("skills/image_flyer_price_reading/SKILL.md",
     "workspace/custom-skills/image_flyer_price_reading/SKILL.md"),
    ("skills/slide-language-pass/SKILL.md",
     "workspace/custom-skills/slide-language-pass/SKILL.md"),

    ("skills/ai-slop-ui/SKILL.md",
     "workspace/custom-skills/ai-slop-ui/SKILL.md"),
    ("skills/hallucination-guard/SKILL.md",
     "workspace/custom-skills/hallucination-guard/SKILL.md"),

    ("skills/learn/SKILL.md",
     "workspace/custom-skills/learn/SKILL.md"),


    ("skills/artifact-screening/SKILL.md",
     "workspace/custom-skills/artifact-screening/SKILL.md"),



    ("tools/reminder_schedule.py", "workspace/tools/reminder_schedule.py"),
    ("tools/pbcopy_check.py", "workspace/tools/pbcopy_check.py"),
    ("tools/backup_coverage_check.py",
     "workspace/tools/backup_coverage_check.py"),
    ("tools/ux_diff_check.py", "workspace/tools/ux_diff_check.py"),
    ("tools/fetch-fallback/fetch.py",
     "workspace/tools/fetch-fallback/fetch.py"),
    ("tools/okf-excludes.example.txt",
     "workspace/tools/okf-excludes.example.txt"),
    ("tools/reference-watch.example.md",
     "workspace/tools/reference-watch.example.md"),

    ("script-registry.md", "workspace/public-docs/script-registry.md"),
    ("scripts-health.md", "workspace/public-docs/scripts-health.md"),
    ("agent-usage-collect.md",
     "workspace/public-docs/agent-usage-collect.md"),
    ("daily-metrics-collect.md",
     "workspace/public-docs/daily-metrics-collect.md"),

    ("token-usage-monitoring.md",
     "workspace/public-docs/token-usage-monitoring.md"),
    ("memory-layering.md", "workspace/public-docs/memory-layering.md"),
    ("design-rationale-and-failures.md",
     "workspace/public-docs/design-rationale-and-failures.md"),
    ("external-skills.md", "workspace/public-docs/external-skills.md"),

    ("maintenance-job-patterns.md",
     "workspace/public-docs/maintenance-job-patterns.md"),

    ("change-measurement.md",
     "workspace/public-docs/change-measurement.md"),
    ("decision-records.md", "workspace/public-docs/decision-records.md"),
    ("reminder-style.md", "workspace/public-docs/reminder-style.md"),
    ("reference-watch.md", "workspace/public-docs/reference-watch.md"),
    ("judge-model-client.md", "workspace/public-docs/judge-model-client.md"),
    ("citation-semantic-check.md",
     "workspace/public-docs/citation-semantic-check.md"),
    ("ui-render.md", "workspace/public-docs/ui-render.md"),
    ("open-loops.md", "workspace/public-docs/open-loops.md"),

    ("chat-title-status.md",
     "workspace/public-docs/chat-title-status.md"),

    ("skills/generative-ui/SKILL.md",
     "workspace/custom-skills/generative-ui/SKILL.md"),
    ("skills/primary_source_web_research/SKILL.md",
     "workspace/custom-skills/primary_source_web_research/SKILL.md"),
    ("skills/slide-production/SKILL.md",
     "workspace/custom-skills/slide-production/SKILL.md"),


    ("run-guardrails.md", "workspace/public-docs/run-guardrails.md"),

    ("optimization-roadmap.md",
     "workspace/public-docs/optimization-roadmap.md"),


    ("optimization-practice.md",
     "workspace/public-docs/optimization-practice.md"),


    ("tools/local-values.example.json",
     "workspace/tools/local-values.example.json"),
    ("tools/settle_sweep.py", "workspace/tools/settle_sweep.py"),


    ("skills/cloudflare-cf/SKILL.md",
     "workspace/custom-skills/cloudflare-cf/SKILL.md"),
    ("skills/exact_surface_route_verification/SKILL.md",
     "workspace/custom-skills/exact_surface_route_verification/SKILL.md"),
    ("skills/ledger-recording/SKILL.md",
     "workspace/custom-skills/ledger-recording/SKILL.md"),
    ("skills/subject-first-design/SKILL.md",
     "workspace/custom-skills/subject-first-design/SKILL.md"),
    ("skills/tool-shelf-auto-register/SKILL.md",
     "workspace/custom-skills/tool-shelf-auto-register/SKILL.md"),


    ("fast_gate.json", "workspace/tools/fast_gate.json"),



    ("tools/bridges/brief_template.py",
     "workspace/tools/bridges/brief_template.py"),
    ("tools/outing_precheck.py",
     "workspace/tools/outing_precheck.py"),
    ("tools/backup_freshness_check.py",
     "workspace/tools/backup_freshness_check.py"),
]



_THIRD_PARTY_SKILLS: list[str] = []
for _skill in _THIRD_PARTY_SKILLS:
    _root = HOME / "workspace" / "env-vault-generalized" / _skill
    for _p in sorted(_root.rglob("*")):
        if _p.is_file():
            _rel = _p.relative_to(_root).as_posix()
            _GENERALIZED_FILES.append(
                (f"{_skill}/{_rel}",
                 f"workspace/custom-skills/{_skill}/{_rel}"))
if _THIRD_PARTY_SKILLS:
    del _skill, _root, _p, _rel

_THIRD_PARTY_DEST_PREFIXES = tuple(
    f"workspace/custom-skills/{s}/" for s in _THIRD_PARTY_SKILLS)


def _is_third_party_dest(dest_rel: str) -> bool:
    ""
    return dest_rel.startswith(_THIRD_PARTY_DEST_PREFIXES)










_REAL_CODE_TOOLS = [

    "bridges/bridges.py",
    "bridges/t3check.py",
    "bridges/BRIEF-PROCEDURES.md",

    "bridges/watch_ack.py",
    "bridges/watch_wait.py",
    "bridges/fastpath_stats.py",
    "bridges/dispatch_journal.py",
    "bridges/expire_stale_leases.py",

    "check_shared_rules_sync.py",
    "cron_breaker.py",
    "optimization_guard.py",





    "bridges/checkpoint_watch.py",
    "bridges/ci_wait.py",
    "bridges/ci_terminal_ack.py",
    "bridges/handoff_stage.py",
    "bridges/stage_ledger.py",
    "bridges/t3_closeout.py",
    "bridges/verify_record.py",
    "bridges/retry_dispatch.py",

    "bridges/WORKER-VERIFY-RULES.md",


    "env_vault_sync.py",
    "env_vault_localize.py",
    "test_env_vault_localize.py",
    "jev_t3.py",




    "jev.py",
    "jev_cite.py",
    "stopvalve_records_sample.jsonl",

    "test_bridges_guard.py",
    "test_bridges_t3check.py",
    "test_budget_inject.py",
    "test_diff_check.py",
    "test_effort_options.py",
    "test_fastpath_fix.py",
    "test_fastpath_handoff.py",
    "test_jev.py",
    "test_jev_cite.py",
    "test_t3check.py",
]






_HOST_STAGING = (HOME / "workspace" / "tools" / "env-vault-private"
                 / "host-src")


_HOST_FILES: list = []

_REQUIRED_GENERALIZED_DESTS = set()

_REAL_CODE_DESTS = (
    {f"workspace/tools/{rel}" for rel in _REAL_CODE_TOOLS}
    | {dest for _, _, dest in _HOST_FILES})









_PRIVATE_DIR = HOME / "workspace" / "tools" / "env-vault-private"
_PROD_CANON_PATH = _PRIVATE_DIR / "prod-canon.json"
_PROD_CANON_MANIFEST = _PRIVATE_DIR / "prod-canon-manifest.json"


def _load_prod_canon() -> dict:
    if not _PROD_CANON_PATH.is_file():
        raise SystemExit(
            "私的正本の登録簿が無いため停止する: "
            f"{_PROD_CANON_PATH}（公開収録と分けた本番正本の所在が"
            "分からないまま削除ミラーを実行しない）")
    return json.loads(_PROD_CANON_PATH.read_text(encoding="utf-8"))


_PROD_CANON = _load_prod_canon()
_PRIVATE_HOST_FILES = [
    (e["remote"], e["staging"]) for e in _PROD_CANON.get("host_files", [])]
_PRIVATE_TOKENS = [t.lower() for t in _PROD_CANON.get("private_tokens", [])]


_PRIVATE_TOKEN_RES = [
    re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])")
    for t in _PRIVATE_TOKENS]


def _private_token_hit(text: str) -> bool:
    low = text.lower()
    return any(r.search(low) for r in _PRIVATE_TOKEN_RES)


def verify_private_canon() -> int:
    ""
    entries = []
    missing = []
    def _record(kind, label, path):
        if not path.is_file() or path.stat().st_size == 0:
            missing.append(label)
            return
        entries.append({
            "kind": kind, "label": label,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size})
    for _remote, staging_rel in _PRIVATE_HOST_FILES:
        _record("host", staging_rel, _HOST_STAGING / staging_rel)
    for e in _PROD_CANON.get("vm_files", []):
        _record("vm", e["path"], HOME / "workspace" / "tools" / e["path"])
    for e in _PROD_CANON.get("generalized_files", []):
        _record("generalized", e["path"],
                HOME / "workspace" / "env-vault-generalized" / e["path"])
    if missing:
        raise SystemExit(
            "私的正本の実物が見つからないため、削除ミラーを実行せず"
            "停止する: " + ", ".join(sorted(missing)))
    _PROD_CANON_MANIFEST.write_text(
        json.dumps({"entries": entries}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    return len(entries)


def fetch_host_sources() -> int:
    ""
    if os.environ.get("ENV_VAULT_SKIP_HOST_FETCH") == "1":
        return 0
    fetched = 0
    for remote, staging_rel, *_ in list(_HOST_FILES) + _PRIVATE_HOST_FILES:
        proc = subprocess.run(
            [str(SSH_HELPER), f"cat {remote}"],
            capture_output=True, timeout=120)
        if proc.returncode != 0 or not proc.stdout:
            raise SystemExit(
                f"ホスト側ファイルの取得に失敗したため停止する: {remote}"
                f" (rc={proc.returncode})")
        if staging_rel.endswith(".py"):

            compile(proc.stdout.decode("utf-8"), staging_rel, "exec")
        dest = _HOST_STAGING / staging_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(proc.stdout)
        tmp.replace(dest)
        fetched += 1
    return fetched


EXTRA_FILES = [

    *[(HOME / "workspace" / "env-vault-generalized" / rel, dest)
      for rel, dest in _GENERALIZED_FILES],
    *[(HOME / "workspace" / "custom-skills" / rel,
       f"workspace/custom-skills/{rel}")
      for rel in _SAFE_CUSTOM_SKILLS],
    *[(HOME / "workspace" / "tools" / rel,
       f"workspace/tools/{rel}")
      for rel in _SAFE_TOOLS],
    *[(HOME / "workspace" / "tools" / rel,
       f"workspace/tools/{rel}")
      for rel in _REAL_CODE_TOOLS],
    *[(_HOST_STAGING / staging_rel, dest)
      for _remote, staging_rel, dest in _HOST_FILES],
]
DIR_SOURCES_EXTRA = []

MANAGED_PREFIXES = [
    "root/", "hooks/", "workspace/tools/", "workspace/custom-skills/",
    "workspace/custom-connectors/", "workspace/bridges-home/",
    "workspace/cron.d/", "workspace/system-cron.d/", "workspace/goals/",
    "workspace/system/", "workspace/public-docs/",
    "workspace/ts-spaces/", "opt-muse/", "workspace/ui-catalog/",
]
KEEP_FILES = {"README.md", ".gitignore", "AGENTS.md", "GUIDE.md",
              "index.yaml", "LICENSE"}


_OBSOLETE_ROOT_FILES = ["START-HERE.md", "OVERVIEW.md"]


EXCLUDE_DIRS = {
    ".git", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache",
    ".tox", ".ruff_cache", ".cache",



    "t3-sweep",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log", ".jsonl", ".tmp", ".swp", ".bak",
                    ".tsbuildinfo"}
EXCLUDE_NAMES = {".DS_Store", ".write-lock"}




EXCLUDE_NAME_SUBSTRINGS = {
    "t3-sweep-inventory", "t3-sweep-candidates",
    "registry-archive-retired-hooks",
}


def dir_excluded(name: str) -> bool:
    return name in EXCLUDE_DIRS or "venv" in name







def name_is_credential_like(name: str) -> bool:
    n = name.lower()
    if n == ".env" or n.startswith(".env.") or n.endswith(".env"):
        return True
    if n.endswith((".pem", ".key", ".keystore", ".p12", ".pfx")):
        return True
    if n.startswith(("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa")):
        return True
    if n in {"credentials.json", "auth.json", "secrets.json", ".netrc",
             "token.json", "access_token.json", "local-values.json",
             "env_vault_keys.local.json"}:
        return True
    if n.endswith(".local.json") or n.startswith("prod-canon"):
        return True
    if n in {"env-vault-private"}:
        return True



    if n == ".envrc" or n == "env.local" or n.endswith(".env.local"):
        return True
    if ("token" in n or "secret" in n) and n.endswith(
            (".txt", ".json", ".local", ".env")):
        return True
    return False




_NL = r"(?:\\r\\n|\\n|\\u000[dD]\\u000[aA]|\\u000[aA])"
SECRET_PATTERNS = [













    ("private_key_block",
     re.compile(r"(?:^\s*-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?"
                r"PRIVATE KEY-----\s*$"
                r"|-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?"
                r"PRIVATE KEY-----(?:" + _NL + r"|\s)*[A-Za-z0-9+/]{40,}"
                r"|-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?"
                r"PRIVATE KEY-----(?:(?:" + _NL + r"\s*){1,2}"
                r"[A-Za-z0-9+/=]{1,}\s*){2,}"
                r"|-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?"
                r"PRIVATE KEY-----"
                r"(?:(?:" + _NL + r")\s*(?:Proc-Type|DEK-Info)\s*:"
                r"[^\n\"]*){1,2}"
                r"(?:(?:" + _NL + r"\s*){1,2}"
                r"[A-Za-z0-9+/=]{1,}\s*){2,})")),
    ("github_token",
     re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("github_fine_grained_pat",
     re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("openai_style_key",
     re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key",
     re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token",
     re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key",
     re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("bearer_literal",
     re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{24,}\b")),





    ("assigned_secret",
     re.compile(r"(?i)[\"']?([A-Za-z0-9_-]*?(?:api[_-]?key|access[_-]?token|"
                r"client[_-]?secret|auth[_-]?token|refresh[_-]?token|"
                r"password|passwd|token|secret))[\"']?\s*[:=]\s*"
                r"[\"']?([^\s\"',;\}\]\)]{8,})[\"']?")),
]





PLACEHOLDER_PREFIXES = (
    "your_", "your-", "example", "placeholder", "changeme", "change-me",
    "xxx", "***", "<", "dummy", "sample", "test", "redacted", "todo",
    "none", "null", "expired", "invalid", "revoked",
    "fake", "mock", "os.environ", "getenv", "process.env", "${",
    "settings.", "config.", "self.", "args.", "env[", "getattr",
)


def looks_placeholder(value: str) -> bool:
    v = value.strip().strip("\"'").lower()
    return any(v.startswith(m) for m in PLACEHOLDER_PREFIXES)


def _inside_string(line: str, pos: int) -> bool:
    ""
    quote = None
    i = 0
    while i < pos:
        c = line[i]
        if quote is not None:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c == "#" or (c == "/" and line[i + 1:i + 2] == "/"):
            return False
        if c in "\"'`":
            quote = c
        i += 1
    return quote is not None









UUID_RESIDUAL = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
UUID_PLACEHOLDERS = {
    "00000000-0000-4000-8000-000000000003",
    "00000000-0000-4000-8000-000000000004",
}



_UUID_DUMMY_RE = re.compile(
    r"00000000-0000-4000-8000-\d{12}", re.IGNORECASE)
_UUID_DUMMIES: dict[str, str] = {}


def _uuid_dummy(value: str) -> str:
    key = value.lower()
    if key not in _UUID_DUMMIES:
        _UUID_DUMMIES[key] = (
            "00000000-0000-4000-8000-"
            f"{len(_UUID_DUMMIES) + 1:012d}")
    return _UUID_DUMMIES[key]


def gate_line_hits(line: str) -> list[str]:
    ""
    hits = []
    for pat_name, pat in SECRET_PATTERNS:
        if pat_name == "assigned_secret":
            for m in pat.finditer(line):
                if not m.lastindex:
                    continue
                v = m.group(m.lastindex)
                if looks_placeholder(v):
                    continue
                vstart = m.start(m.lastindex)









                kend = m.end(1)
                sep_pos = None
                for i in range(kend, vstart):
                    if line[i] in ":=":
                        sep_pos = i
                        break
                if sep_pos == kend:
                    if _inside_string(line, m.start(1)):
                        continue






                quoted = (vstart > 0 and line[vstart - 1] in "\"'`") \
                    or v[:1] in "\"'`"
                if (not quoted and sep_pos is not None
                        and line[sep_pos] == ":"
                        and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", v)):
                    continue
                if not quoted:
                    if "(" in v or v[:1] in "$<{":
                        continue



                    if re.match(r"^[A-Za-z_][A-Za-z0-9_.]*\[", v):
                        continue
                hits.append(pat_name)
                break
        elif pat.search(line):
            hits.append(pat_name)
    if any(m.group(0).lower() not in UUID_PLACEHOLDERS
           and not _UUID_DUMMY_RE.fullmatch(m.group(0))
           for m in UUID_RESIDUAL.finditer(line)):
        hits.append("uuid_residual")
    return hits



TAILNET_HOST = re.compile(r"[\w.-]+\.ts\.net\b")
TAILNET_IP = re.compile(
    r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b")
EMAIL_ADDR = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


MAC_ADDR = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
DEVICE_ID = re.compile(
    r"(device_id[\"']?\s*[:=]?\s*[\"']?)"
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")




UUID_ANY = UUID_RESIDUAL





MACHINE_NAMES = [(re.compile(pat), repl)
                 for pat, repl in _KEYS["machine_patterns"]]
TAILNET_ID = re.compile(_KEYS["tailnet_id_pattern"])
USER_ACCOUNT = re.compile(_KEYS["user_account_pattern"])



WEATHER_URL = re.compile(r"<weather-url>")






SPACE_PERSONAL_REPLACEMENTS = [tuple(x) for x in
                               _KEYS["space_personal_replacements"]]












IDENTITY_REPLACEMENTS = [tuple(x) for x in _KEYS["identity_replacements"]]


def sanitize(text: str) -> tuple[str, int]:
    n = 0
    text, k = TAILNET_HOST.subn("<tailnet-host>", text)
    n += k
    text, k = TAILNET_IP.subn("<tailnet-ip>", text)
    n += k

    text, k = EMAIL_ADDR.subn(
        lambda m: m.group(0)
        if m.group(0).lower() == "git@github.com" else "<email>", text)
    n += k
    text, k = MAC_ADDR.subn("<mac-address>", text)
    n += k
    text, k = DEVICE_ID.subn(r"\g<1><device-id>", text)
    n += k
    text, k = UUID_ANY.subn(lambda m: _uuid_dummy(m.group(0)), text)
    n += k
    for pat, repl in MACHINE_NAMES:
        text, k = pat.subn(repl, text)
        n += k
    text, k = TAILNET_ID.subn("<tailnet>", text)
    n += k
    text, k = USER_ACCOUNT.subn("<user>", text)
    n += k
    text, k = WEATHER_URL.subn("<weather-url>", text)
    n += k
    return text, n


_CJK_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
_KANJI = r"\u4e00-\u9fff"


def _replace_guarded(text: str, old: str, new: str) -> tuple[str, int]:
    ""
    if _CJK_RE.search(old) and not _CJK_RE.search(new):
        return re.subn(
            r"(?<![" + _KANJI + r"])" + re.escape(old)
            + r"(?![" + _KANJI + r"])", new, text)
    k = text.count(old)
    return (text.replace(old, new), k) if k else (text, 0)


def sanitize_space_personal(text: str) -> tuple[str, int]:
    n = 0
    for old, new in SPACE_PERSONAL_REPLACEMENTS:
        text, k = _replace_guarded(text, old, new)
        n += k
    return text, n


def sanitize_identity(text: str) -> tuple[str, int]:
    n = 0
    for old, new in IDENTITY_REPLACEMENTS:
        text, k = _replace_guarded(text, old, new)
        n += k
    return text, n


def anonymize_dest(dest_rel: str) -> str:
    ""
    for old, new in IDENTITY_REPLACEMENTS:
        dest_rel = dest_rel.replace(old, new)
    return dest_rel










_STRIP_DESTS = {
    "workspace/tools/jev.py",
    "workspace/tools/test_jev.py",
    "workspace/tools/bridges/BRIEF-PROCEDURES.md",
    "workspace/tools/bridges/bridges.py",
    "workspace/tools/bridges/fastpath_stats.py",
    "workspace/tools/optimization_guard.py",
    "workspace/tools/test_fastpath_fix.py",
    "workspace/tools/bridges/t3check.py",
}


def _strip_private_from_bridges(text: str) -> tuple[str, int]:
    ""
    spec = _PROD_CANON.get("strip") or {}
    commands = set(spec.get("commands") or [])
    removed = 0
    for old, new in (spec.get("renames") or {}).items():
        removed += text.count(old)
        text = text.replace(old, new)
    for key in spec.get("service_keys") or []:
        text, k = re.subn(rf'"{re.escape(key)}": (?:\d+|"[^"]*")(?:,\s*|(?=\}}))',
                          "", text)

        text, k2 = re.subn(rf'kind != "{re.escape(key)}" and ', "", text)
        removed += k2
        if len(key) > 2:



            text, k2 = re.subn(
                rf'(?mi)^[^\n]*\b{re.escape(key)}\b[^\n]*\n',
                lambda m: "" if m.group(0).lstrip().startswith("#")
                or "always uses its legacy port" in m.group(0)
                or "is excluded from the first migration" in m.group(0)
                else m.group(0), text)
            removed += k2
        removed += k

        text, k = re.subn(rf"\b{re.escape(key)} \d+, ", "", text)
        removed += k
    lines = text.splitlines(keepends=True)
    out, i, dropping_cont = [], 0, False
    need_if = False
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"  bridges\.py (\S+)", ln)
        if m and m.group(1) in commands:
            removed += 1; dropping_cont = True; i += 1; continue
        if dropping_cont and ln.startswith(" " * 20):
            removed += 1; i += 1; continue
        dropping_cont = False
        if re.match(r"  \S+\s+https://", ln) and \
                ln.split()[0] in (spec.get("service_keys") or []):
            removed += 1; i += 1; continue
        if ln.startswith("  For ") and any(c in ln for c in commands):
            removed += 1; i += 1
            if i < len(lines) and lines[i].startswith("  ") and \
                    not lines[i].startswith("  bridges.py"):
                removed += 1; i += 1
            continue

        headers = spec.get("drop_comment_headers") or []
        if ln.startswith("# ---") and any(h in ln for h in headers):
            while i < len(lines) and (lines[i].startswith("#")
                                      or not lines[i].strip()):
                removed += 1; i += 1
            continue
        m = re.match(r"def (\w+)\(", ln)
        if m and m.group(1) in (spec.get("drop_functions") or []):
            i += 1; removed += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t"))
                                      or not lines[i].strip()):
                removed += 1; i += 1
            continue
        if m and m.group(1) in (spec.get("stub_functions") or []):
            out.append(ln)
            out.append("    # Usage-based dispatch gating is not part "
                       "of the published copy.\n")
            out.append("    return None\n")
            i += 1; removed += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t"))
                                      or not lines[i].strip()):
                removed += 1; i += 1
            continue
        m = re.match(r"(\w+) = ", ln)
        if m and m.group(1) in (spec.get("drop_assignments") or []):
            removed += 1; i += 1
            while i < len(lines) and lines[i].startswith((" ", "\t")) \
                    and lines[i].strip().endswith(")"):
                removed += 1; i += 1
            continue



        m = re.match(
            r'    (if|elif) cmd (?:== "(\S+)"|in \(([^)]*)\)):', ln)
        if m:
            cmds = [m.group(2)] if m.group(2) else \
                re.findall(r'"([^"]+)"', m.group(3))
            if cmds and all(c in commands for c in cmds):
                if m.group(1) == "if":
                    need_if = True
                removed += 1; i += 1
                while i < len(lines):
                    nxt = lines[i]
                    if nxt.strip() and not nxt.startswith(" " * 8):
                        break
                    removed += 1; i += 1
                continue
            if need_if and m.group(1) == "elif":
                ln = "    if" + ln[len("    elif"):]
                need_if = False
                removed += 1
        out.append(ln); i += 1
    text = "".join(out)

    text, k = re.subn(r"(?m)^[ \t]+\n", "", text)
    removed += k
    return text, removed


def _drop_between(lines, start_pred, end_pred):
    ""
    start = next(i for i, ln in enumerate(lines) if start_pred(ln))
    end = next(i for i in range(start + 1, len(lines))
               if end_pred(lines[i]))
    return lines[:start] + lines[end:], end - start


def strip_terms_risky_code(text: str, dest_rel: str) -> tuple[str, int]:
    ""
    removed0 = 0
    for old, new in ((_PROD_CANON.get("strip") or {})
                     .get("global_renames") or {}).items():
        removed0 += text.count(old)
        text = text.replace(old, new)
    if dest_rel not in _STRIP_DESTS:
        return text, removed0
    lines = text.splitlines(keepends=True)
    removed = removed0
    _jev = (_PROD_CANON.get("generalize") or {}).get("jev_strip") or {}
    if dest_rel.endswith("tools/jev.py"):
        if not _jev:
            raise SystemExit("jev strip spec missing; stopping")
        lines, k = _drop_between(
            lines,
            lambda ln: ln.startswith(_jev["doc_start"]),
            lambda ln: ln.startswith(_jev["doc_end"]))
        removed += k
        text = "".join(lines)
        text, k = re.subn(_jev["assign_re"], "", text,
                          flags=re.MULTILINE)
        removed += k
        text, k = re.subn(_jev["route_re"], _jev["route_repl"], text)
        if k != 1:
            raise SystemExit("jev.py route strip failed; stopping")
        text, k = re.subn(_jev["auth_re"], _jev["auth_repl"], text)
        if k != 1:
            raise SystemExit("jev.py auth strip failed; stopping")
        removed += 2



        text, k = re.subn(
            r"^from dynamic_credentials import "
            r"DynamicCredentialError, add_surrogate_to_request$",
            "try:\n"
            "    from dynamic_credentials import (\n"
            "        DynamicCredentialError, add_surrogate_to_request)\n"
            "except Exception:  # published copy: no surrogate helper\n"
            "    import types as _types\n"
            "    _stub = _types.ModuleType('dynamic_credentials')\n"
            "    class DynamicCredentialError(Exception):\n"
            "        pass\n"
            "    def add_surrogate_to_request(req, name, "
            "allowed_hosts=None):\n"
            "        raise DynamicCredentialError(\n"
            '            "dynamic_credentials unavailable")\n'
            "    _stub.DynamicCredentialError = "
            "DynamicCredentialError\n"
            "    _stub.add_surrogate_to_request = "
            "add_surrogate_to_request\n"
            "    sys.modules.setdefault('dynamic_credentials', _stub)",
            text, flags=re.MULTILINE)
        if k != 1:
            raise SystemExit("jev.py import guard failed")
        removed += k
    elif dest_rel.endswith("tools/test_jev.py"):
        lines = [ln for ln in lines
                 if not ln.startswith(_jev["test_assign_prefix"])]
        lines, k = _drop_between(
            lines,
            lambda ln: ln.startswith(_jev["test_start"]),
            lambda ln: ln.startswith('if __name__'))
        removed += k + 1
        text = "".join(lines)
    elif dest_rel.endswith("tools/bridges/bridges.py"):
        text, k = _strip_private_from_bridges(text)
        removed += k




        text, k = re.subn(
            r"(?ms)^try:\n"
            r"    from dynamic_credentials import "
            r"add_surrogate_to_request, DynamicCredentialError\n"
            r"except Exception as _cred_exc:.*?\n"
            r"(?=\n_warned_unauth = set\(\))",
            "try:\n"
            "    from dynamic_credentials import (\n"
            "        add_surrogate_to_request, DynamicCredentialError)\n"
            "    _CRED_UNAVAILABLE = None\n"
            "except Exception as _cred_exc:\n"
            "    # Published copy: import stays possible without the\n"
            "    # credential helper; sending fails closed in call()\n"
            "    # unless BRIDGES_ALLOW_UNAUTH=1 is set explicitly for\n"
            "    # local pre-token testing.\n"
            "    add_surrogate_to_request = None\n"
            "    _CRED_UNAVAILABLE = type(_cred_exc).__name__\n",
            text, count=1)
        if k != 1:
            raise SystemExit("bridges.py import guard failed")
        removed += k
        text, k = re.subn(
            r"(?m)^def call\(kind, path, body=None, timeout=180\):\n"
            r"    url = bridge_url\(kind, path\)$",
            "def call(kind, path, body=None, timeout=180):\n"
            "    if add_surrogate_to_request is None and \\\n"
            '            os.environ.get("BRIDGES_ALLOW_UNAUTH") != "1":\n'
            "        raise SystemExit(\n"
            '            "error: dynamic_credentials unavailable "\\n'
            '            f"({_CRED_UNAVAILABLE}); refusing to send "\\n'
            '            "without authentication (set "\\n'
            '            "BRIDGES_ALLOW_UNAUTH=1 only for local "\\n'
            '            "pre-token testing)")\n'
            "    url = bridge_url(kind, path)",
            text, count=1)
        if k != 1:
            raise SystemExit("bridges.py call guard failed")
        removed += k
        lines = text.splitlines(keepends=True)
    elif dest_rel.endswith("BRIEF-PROCEDURES.md"):
        spec = _PROD_CANON.get("strip") or {}
        for start_h, end_h in spec.get("brief_drop_sections") or []:
            lines, k = _drop_between(
                lines, lambda ln, h=start_h: ln.startswith(h),
                lambda ln, h=end_h: ln.startswith(h))
            removed += k
        for start_h, end_h, repl_text in \
                spec.get("brief_abstract_sections") or []:
            start = next(i for i, ln in enumerate(lines)
                         if ln.startswith(start_h))
            end = next(i for i in range(start + 1, len(lines))
                       if lines[i].startswith(end_h))
            removed += end - start
            lines = lines[:start] + [repl_text] + lines[end:]
        text = "".join(lines)



        for name in ("BRIEF-PROCEDURES-history.md",
                     "evaluation-design/draft-v2.md",
                     "external-evaluation-v1.md",
                     "decisions/INDEX.tsv",
                     "decisions/brief-craft.md",
                     "env_vault_precheck.py",
                     "incident-log.md",
                     "REGISTRY.md",
                     "PIPELINE.md"):
            text, k = re.subn(
                r"\[([^\]]+)\]\([^)]*" + re.escape(name) + r"\)",
                r"\1（未収録）", text)
            removed += k
            text = text.replace(name, name + "（未収録）")
            text = text.replace("（未収録）（未収録）", "（未収録）")
    elif dest_rel.endswith("bridges/fastpath_stats.py"):


        for name, env in (("MANDATE_FROM", "FASTPATH_MANDATE_FROM"),
                          ("MECHANIZE_FROM", "FASTPATH_MECHANIZE_FROM")):
            text, k = re.subn(
                rf"^{name} = .*$",
                f"{name} = datetime.fromisoformat(os.environ.get("
                f'"{env}", "2000-01-01T00:00:00+00:00"))',
                text, flags=re.MULTILINE)
            if k != 1:
                raise SystemExit(
                    f"fastpath_stats.py {name} の環境変数化に失敗")
            removed += k
    elif dest_rel.endswith("tools/optimization_guard.py"):

        text, k = re.subn(
            r"^LLM_GATE_REQUIRED_FROM = .*$",
            "LLM_GATE_REQUIRED_FROM = date.fromisoformat("
            "os.environ.get("
            '"OPT_GUARD_LLM_GATE_FROM", "2000-01-01"))',
            text, flags=re.MULTILINE)
        if k != 1:
            raise SystemExit(
                "optimization_guard.py の環境変数化に失敗")
        removed += k
    elif dest_rel.endswith("tools/test_fastpath_fix.py"):
        text = text.replace(
            'os.path.join(HERE, "..", "work")',
            'os.path.join(HERE, "bridges")')
        text = text.replace("このファイルの隣の ../work",
                            "このファイルの隣の bridges/")
        text = text.replace("変更後の写し（work）", "変更後の写し")


        text, k = re.subn(
            r"(?m)^        reg = fs\.MECHANIZE_FROM"
            r" - timedelta\(hours=1\)\n"
            r"(?:.*\n)*?        if reg < now\(\)"
            r" - timedelta\(days=2\):\n"
            r"            self\.skipTest\([^\n]*\)\n",
            "        _orig = fs.MECHANIZE_FROM\n"
            "        fs.MECHANIZE_FROM = now() - timedelta(hours=1)\n"
            "        self.addCleanup(setattr, fs, "
            '"MECHANIZE_FROM", _orig)\n'
            "        reg = fs.MECHANIZE_FROM - timedelta(hours=1)\n",
            text, count=1)
        removed += 1 + k
    elif dest_rel.endswith("bridges/t3check.py"):

        text = text.replace(
            'if "strong" in m:',
            'if "strong" in m:')
        text = text.replace(
            'if "mid" in m:',
            'if "mid" in m:')
        text = text.replace(
            'if "other" in m:', 'if "other" in m:')
        removed += 1


        for old, new in (
                ("provider_b_submit.py が送信前に自動実行する",
                 "provider_b_submit.py（未収録）が送信前に自動実行する"),
                ("provider_b_submit.py が送信前に自動実行し",
                 "provider_b_submit.py（未収録）が送信前に自動実行し"),
                ("~/workspace/your_files/ai-usage-inventory/",
                 "具体化チェックシート（未収録）の置き場/")):
            k = text.count(old)
            if k:
                text = text.replace(old, new)
                removed += k


        lines = text.splitlines(keepends=True)
        starts = [i for i, ln in enumerate(lines)
                  if ln.lstrip().startswith("#") and "1体順次（" in ln]
        if starts:
            start = starts[0]
            end = next(i for i in range(start + 1, len(lines))
                       if lines[i].startswith("    return fails, warns"))
            removed += end - start
            lines = lines[:start] + lines[end:]
            text = "".join(lines)
    if dest_rel.endswith(".py"):
        compile(text, dest_rel, "exec")
    return text, removed










_GENERALIZE = _PROD_CANON.get("generalize") or {}
if not _GENERALIZE.get("model_placeholders") or \
        not _GENERALIZE.get("port_placeholders"):
    raise SystemExit(
        "generalize tables missing from private registry; stopping")
_MODEL_PLACEHOLDERS = dict(_GENERALIZE["model_placeholders"])
_MODEL_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(_MODEL_PLACEHOLDERS) + r")(?![A-Za-z])",
    re.IGNORECASE)



_MODEL_NAMES_SORTED = sorted(_MODEL_PLACEHOLDERS, key=len, reverse=True)
_MODEL_CAMEL_RE = re.compile(
    r"(?<![A-Za-z])("
    + "|".join(_MODEL_NAMES_SORTED
               + [n.capitalize() for n in _MODEL_NAMES_SORTED])
    + r")(?=[A-Z])"
    r"|(?<=[a-z0-9])("
    + "|".join(n.capitalize() for n in _MODEL_NAMES_SORTED)
    + r")(?=[A-Z]|[^A-Za-z]|$)")

_other_model_RE = re.compile(r"(?<![A-Za-z0-9])<other-model>(?![A-Za-z0-9])", re.IGNORECASE)
_PORT_PLACEHOLDERS = dict(_GENERALIZE["port_placeholders"])
_PORT_RE = re.compile(
    r"\b(" + "|".join(_PORT_PLACEHOLDERS) + r")\b")
_DUMMY_DATE = "2000-01-01"


def _model_sub(m: re.Match) -> str:
    name = _MODEL_PLACEHOLDERS[m.group(1).lower()]
    if m.group(1).isupper():

        return name.replace("-", "_").upper()
    before = m.string[m.start() - 1] if m.start() else ""
    after = m.string[m.end()] if m.end() < len(m.string) else ""
    if before == "_" or after == "_" or before.isalnum():
        return name.replace("-", "_")
    if before in "-/" or after in "-/":


        return f"<{name}>"




    if before not in "\"'`" and after not in "\"'`":
        if (before in " \t([,=:{+-*/%<>!&|" or before == "") and \
                after in " \t=.,:)[}+-*/%<>!&|":
            return name.replace("-", "_")
    return f"<{name}>"


def sanitize_generalize(text: str, dest_rel: str) -> tuple[str, int]:
    ""
    n = 0

    def sub(pat, repl, flags=0):
        nonlocal text, n
        text, k = re.subn(pat, repl, text, flags=flags)
        n += k



    for _old, _new in _GENERALIZE.get("context_replacements") or []:
        sub(re.escape(_old), _new, flags=re.IGNORECASE)



    for _real, _ph in _MODEL_PLACEHOLDERS.items():
        if _ph.startswith("provider-"):
            sub(rf"(?<![A-Za-z]){_real}Agent(?![A-Za-z])",
                f"<{_ph}>Agent", flags=re.IGNORECASE)
            sub(rf"(?<![A-Za-z]){_real.capitalize()}Agent(?![A-Za-z])",
                _ph.replace("-", "").capitalize() + "Agent")



    for _real, _ph in _MODEL_PLACEHOLDERS.items():
        _camel = "".join(w.capitalize() for w in _ph.split("-"))
        sub(rf"(?<![A-Za-z]){_real}(?=[A-Z])", _camel,
            flags=re.IGNORECASE)
        sub(rf"(?<=[a-z0-9]){_real.capitalize()}"
            rf"(?=[A-Z]|[^A-Za-z]|$)", _camel)
    sub(r"<proj" + r"ect-[a-z0-9-]+>", "<app>")

    for _pat, _repl in _GENERALIZE.get("fingerprint_replacements") or []:
        sub(_pat, _repl)
    sub(r"(?i)\bbearer token:", "bearer <redacted>:")
    sub(r'"bridges-home"', '"bridges-home"')


    sub(r"\bcustom\.(?!host-)([a-z][a-z0-9_-]*)", r"custom.host-\1")

    for _old, _new in _GENERALIZE.get("exact_replacements") or []:
        k = text.count(_old)
        if k:
            text = text.replace(_old, _new)
            n += k
    text, k = _PORT_RE.subn(
        lambda m: _PORT_PLACEHOLDERS[m.group(1)], text)
    n += k

    for old, new in _GENERALIZE.get("contract_replacements") or []:
        k = text.count(old)
        if k:
            text = text.replace(old, new)
            n += k






    _protected: list[str] = []

    def _stash(m):
        _protected.append(m.group(0))
        return "\x00%d\x00" % (len(_protected) - 1)

    def _stash_value(value: str) -> str:
        _protected.append(value)
        return "\x00%d\x00" % (len(_protected) - 1)

    if "\x00" not in text:
        text = re.sub(
            r"(?i)(protocolVersion[\"']?\s*[:=]\s*[\"'])"
            r"(20\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))",
            lambda m: m.group(1) + _stash_value(m.group(2)),
            text)
    sub(r"(?<!\d)20\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!\d)",
        _DUMMY_DATE)
    sub(r"(?<!\d)20\d\d/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12]\d|3[01])(?!\d)",
        "2000/01/01")
    sub(r"(?<!\d)20\d\d-(?:0[1-9]|1[0-2])(?![-\d])", "2000-01")
    sub(r"(?<!\d)20\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?!\d)",
        "20000101")
    sub(r"20\d\d年(?:1[0-2]|[1-9])月(?:3[01]|[12]\d|[1-9])日",
        "2000年1月1日")
    sub(r"20\d\d年(?:1[0-2]|[1-9])月", "2000年1月")
    sub(r"\bdate\(20\d\d,\s*\d{1,2},\s*\d{1,2}\)",
        "date(2000, 1, 1)")


    def _datetime_dummy(m):
        extra = m.group(0).count(",") - 2
        return "datetime(2000, 1, 1" + ", 0" * extra
    text, k = re.subn(
        r"\bdatetime\(20\d\d,\s*\d{1,2},\s*\d{1,2}"
        r"(?:,\s*\d{1,2}){0,3}", _datetime_dummy, text)
    n += k
    sub(r"\(2000-01-01 \d{1,2}:\d{2}(?::\d{2})? JST\)",
        "(2000-01-01)")
    sub(r"2000-01-01 \d{1,2}:\d{2}(?::\d{2})? JST", "2000-01-01")

    sub(r"2000-01-01[〜~]\d{1,2}(?!\d)", "2000-01-01")
    sub(r"2000-01[〜~]\d{1,2}(?!\d)", "2000-01")
    for _i, _orig in enumerate(_protected):
        text = text.replace("\x00%d\x00" % _i, _orig)

    text, k = _MODEL_RE.subn(_model_sub, text)
    n += k
    text, k = _other_model_RE.subn(
        lambda m: ("other_model"
                   if (m.start() and m.string[m.start() - 1] in "_-")
                   or (m.end() < len(m.string)
                       and m.string[m.end()] in "_-")
                   else "<other-model>"), text)
    n += k



    sub(r"(<(?:strong|mid|light|other)-model>) \d+\.\d+\b",
        r"\1")
    sub(r"(<provider-[ab]>) \d+ (<(?:strong|mid|light|other)-model>)",
        r"\1 \2")
    sub(r"(<(?:strong|mid|light|other)-model>)-\d+-\d+\b", r"\1")
    sub(r"(?<![A-Za-z0-9])other-model(?![A-Za-z0-9])", "other-model")

    sub(r"--other(?![A-Za-z0-9-])", "--other")
    sub(r"(?<![A-Za-z0-9_.])<other-model>(?![A-Za-z0-9_])", "<other-model>")
    sub(r"(?<![A-Za-z0-9_])other(?![A-Za-z0-9_])", "other")
    sub(r"(?<![A-Za-z0-9])(?:<instance-x>|<instance-x>|<instance-x>)(?![A-Za-z0-9])",
        "<instance-x>", flags=re.IGNORECASE)
    sub(r"(<(?:strong|mid|light|other)-model>)-v\d+\.\d+-[a-z]+",
        r"\1")
    sub(r"(<(?:strong|mid|light|other)-model>)-go(?![A-Za-z0-9])",
        r"\1")
    sub(r"\bother_model-\d+-", "other_model-")

    sub(r"\b(?:Issue|PR) #\d+", lambda m: m.group(0).split(" ")[0])
    sub(r"\bEXP-\d+", "EXP")
    sub(r"\brun #\d+", "run")
    sub(r"要修正\d+件", "要修正")
    sub(r"(<app>)#\d+", r"\1#<n>")
    sub(r"issue#\d+", "issue#<n>")
    sub(r"\bPR #\d+ impl", "PR impl")

    sub(r"\b(strong|mid|light|other)_model \d+(?:\.\d+)?\b",
        r"\1_model")
    sub(r"\b(provider_[ab]) \d+ ((?:strong|mid|light|other)_model)",
        r"\1 \2")
    sub(r"(<(?:strong|mid|light|other)-model>)-\d+-\d+\b", r"\1")
    sub(r"\b((?:strong|mid|light|other)_model)-\d+-\d+\b", r"\1")
    sub(r"(<provider-[ab]>) \d+ (<(?:strong|mid|light|other)-model>)",
        r"\1 \2")

    sub(r"(<provider-[ab]>) \d+(?:\.\d+)? "
        r"((?:strong|mid|light|other)_model)", r"\1 \2")
    sub(r"\b(provider_[ab]) \d+(?:\.\d+)? "
        r"(<(?:strong|mid|light|other)-model>)", r"\1 \2")
    sub(r"(<provider-[ab]>) \d+(?:\.\d+)? "
        r"((?:strong|mid|light|other)-model)", r"\1 \2")

    sub(r"(?<![A-Za-z0-9])\d+\.\d+-"
        r"((?:strong|mid|light|other)_model)", r"\1")
    sub(r"(?<![A-Za-z0-9])\d+\.\d+-"
        r"(<(?:strong|mid|light|other)-model>)", r"\1")
    sub(r"(?<![A-Za-z0-9])\d+\.\d+_"
        r"((?:strong|mid|light|other)_model)", r"\1")

    sub(r"(?<![A-Za-z0-9])\d+\\\.\d+-"
        r"((?:strong|mid|light|other)_model)", r"\1")
    sub(r"(?<![A-Za-z0-9])\d+\\\.\d+_"
        r"((?:strong|mid|light|other)_model)", r"\1")

    sub(r'if "<(strong|mid)-model>" in m or "<\1-model>" in m:',
        r'if "\1" in m:')
    sub(r'if "other" in m:', 'if "other" in m:')


    sub(r"(<[a-z-]+-model>)[-_.]\d[0-9A-Za-z.-]*", r"\1")
    sub(r'("<[a-z-]+>" in m) or \1', r"\1")
    sub(r"(<[a-z-]+-model>)/\1", r"\1")
    sub(r"<<([a-z-]+-model)>>", r"<\1>")
    sub(r'("<[a-z-]+-model>")(?:, \1)+', r"\1")


    sub(r'"/home/<user>/workspace/tools/jev\.py"',
        'os.path.join(os.path.dirname(os.path.abspath(__file__)), '
        '"jev.py")')
    sub(r'"<home>/workspace/tools/jev\.py"',
        'os.path.join(os.path.dirname(os.path.abspath(__file__)), '
        '"jev.py")')
    sub(r'"/home/[^"/]+/workspace/tools/jev\.py"',
        'os.path.join(os.path.dirname(os.path.abspath(__file__)), '
        '"jev.py")')
    sub(r'"/home/[^"/]+/workspace/tools/host-ssh/ssh-host\.sh"',
        'os.environ.get("HOST_SSH_HELPER", os.path.join('
        'os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '
        '"host-ssh", "ssh-host.sh"))')
    sub(r'"/home/[^"/]+/workspace/tools/bridges"',
        'os.path.dirname(os.path.abspath(__file__))')
    sub(r'"/opt/[^"/]+/bin/github"',
        'os.environ.get("GITHUB_CLI_BIN", "github")')
    sub(r'"/home/<user>/<host-stack>/compose\.yml"',
        'os.environ.get("HOST_COMPOSE_FILE", '
        'os.path.expanduser("~/<host-stack>/compose.yml"))')
    sub(r'os.path.expanduser("~/consult-ledger")',
        'os.path.expanduser("~/consult-ledger")')

    sub(r'^BASE = "http://127\.0\.0\.1:\d+"$',
        'BASE = os.environ.get("T3_BASE", '
        '"http://127.0.0.1:10027")', flags=re.MULTILINE)
    sub(r'ws://127\.0\.0\.1:\d+/ws\?wsTicket=',
        'ws://127.0.0.1:10027/ws?wsTicket=')
    return text, n




def apply_public_copy_fixes(text, dest_rel):
    return text, 0




def _residual_patterns():
    pats = [
        ("model_name", _MODEL_RE),
        ("model_name_camel", _MODEL_CAMEL_RE),
        ("real_port", _PORT_RE),
        ("real_date", re.compile(
            r"(?<!\d)20(?!00)\d\d-(?:0[1-9]|1[0-2])"
            r"-(?:0[1-9]|[12]\d|3[01])(?!\d)")),
        ("real_date_slash", re.compile(
            r"(?<!\d)20(?!00)\d\d/(?:0[1-9]|1[0-2])"
            r"/(?:0[1-9]|[12]\d|3[01])(?!\d)")),
        ("real_date_month", re.compile(
            r"(?<!\d)20(?!00)\d\d-(?:0[1-9]|1[0-2])(?![-\d])")),
        ("real_date_compact", re.compile(
            r"(?<!\d)20(?!00)\d\d(?:0[1-9]|1[0-2])"
            r"(?:0[1-9]|[12]\d|3[01])(?!\d)")),
        ("real_date_japanese", re.compile(
            r"20(?!00)\d\d年(?:1[0-2]|[1-9])月")),
        ("real_datetime_literal", re.compile(
            r"\b(?:date|datetime)\(20(?!00)\d\d,"
            r"|2000-01-01 \d{1,2}:\d{2} JST")),
        ("model_version", re.compile(
            r"<(?:strong|mid|light|other)-model> \d+\.\d+|"
            r"<(?:strong|mid|light|other)-model>-\d+-\d+|"
            r"<provider-[ab]> \d+ <(?:strong|mid|light|other)-model>|"
            r"<provider-[ab]> \d+(?:\.\d+)? "
            r"(?:(?:strong|mid|light|other)_model|"
            r"(?:strong|mid|light|other)-model)|"
            r"(?<![A-Za-z0-9])\d+\.\d+[-_]"
            r"(?:(?:strong|mid|light|other)_model|"
            r"<(?:strong|mid|light|other)-model>)|"
            r"(?<![A-Za-z0-9])\d+\\\.\d+[-_]"
            r"(?:(?:strong|mid|light|other)_model|"
            r"<(?:strong|mid|light|other)-model>)|"
            r"\b(?:strong|mid|light|other)_model \d+(?:\.\d+)?\b|"
            r"(?<![A-Za-z0-9])other-model(?![A-Za-z0-9])")),
        ("history_number", re.compile(
            r"\b(?:Issue|PR) #\d+|\bEXP-\d+|\brun #\d+|"
            r"要修正\d+件")),
        ("contract_term", re.compile(
            "|".join(re.escape(t) for t in
                     _GENERALIZE.get("contract_terms") or ["$^"]))),
        ("unmasked_abbrev", re.compile(
            _GENERALIZE.get("unmasked_pattern") or "$^",
            re.IGNORECASE)),
        ("abs_home_path", re.compile(
            r"/home/(?!<)[A-Za-z0-9_.-]+/|/opt/(?!<)[A-Za-z0-9_.-]+/bin/")),
        ("ua_spoof", re.compile("Mozilla" + r"/5\.0")),




        ("email_shape", EMAIL_ADDR),
        ("tailnet_host_shape", TAILNET_HOST),
        ("tailnet_ip_shape", TAILNET_IP),
        ("mac_shape", MAC_ADDR),
        ("abs_private_path", re.compile(
            r"/(?:srv|Users|root)/(?!<|your-)[A-Za-z0-9_.-]+/")),
        ("connector_key_shape", re.compile(
            r"\bcustom\.(?!host-)[a-z][a-z0-9_-]*\b")),
    ]

    for pat, _repl in _GENERALIZE.get("fingerprint_replacements") or []:
        pats.append(("config_fingerprint", re.compile(pat)))
    return pats


_RESIDUAL_PATTERNS = _residual_patterns()


_SELF_DEST = "workspace/tools/env_vault_sync.py"



_THIRD_PARTY_IDENTITY_ALLOW = set()


def residual_hits(rel: str, line: str) -> list[str]:
    ""
    hits = []
    if not _is_third_party_dest(rel):
        if _private_token_hit(line):
            hits.append("residual:private_canon")
    if _is_third_party_dest(rel):
        return hits


    _date_exempt = "protocolVersion" in line
    for name, pat in _RESIDUAL_PATTERNS:
        for m in pat.finditer(line):
            if name == "real_date" and m.group(0) == _DUMMY_DATE:
                continue
            if (name.startswith("real_date")
                    or name == "real_datetime_literal") \
                    and _date_exempt:
                continue
            if name == "email_shape" and (
                    m.group(0).lower() == "git@github.com"
                    or m.group(0).lower().endswith(
                        "@users.noreply.github.com")):
                continue
            hits.append(f"residual:{name}")
            break
    return hits




_CONTEXT_TERMS = list(_GENERALIZE.get("context_terms") or [])
_CONTEXT_RE = re.compile("|".join(re.escape(t) for t in _CONTEXT_TERMS),
                         re.IGNORECASE)




_PERSONAL_CONTEXT_TERMS = set(
    _GENERALIZE.get("personal_context_terms") or [])
_CONTEXT_ALLOWED = {

    "workspace/tools/env_vault_sync.py":
        {"obsidian", "tailscale", "tailnet"},


    "workspace/tools/bridges/bridges.py":
        {"tailscale", "tailnet"},
    "workspace/tools/bridges/BRIEF-PROCEDURES.md": {"obsidian"},

    "workspace/tools/env_vault_localize.py": {"tailnet"},
    "workspace/tools/test_env_vault_localize.py": {"tailnet"},

    "workspace/tools/test_t3check.py": {"tailnet"},
    "workspace/tools/local-values.example.json": {"tailnet"},

    "index.yaml": {"tailnet", "tailscale"},
}
assert not any(terms & _PERSONAL_CONTEXT_TERMS
               for terms in _CONTEXT_ALLOWED.values())


def context_hits(rel: str, text: str) -> list[str]:
    ""
    allowed = _CONTEXT_ALLOWED.get(rel, set())
    return sorted({m.group(0).lower()
                   for m in _CONTEXT_RE.finditer(text)} - allowed)








def _forbidden_left_sides() -> dict[str, tuple[str, str]]:
    strip = _PROD_CANON.get("strip") or {}
    tables = [
        ("identity", IDENTITY_REPLACEMENTS),
        ("space_personal", SPACE_PERSONAL_REPLACEMENTS),
        ("exact", _GENERALIZE.get("exact_replacements") or []),
        ("context", _GENERALIZE.get("context_replacements") or []),
        ("contract", _GENERALIZE.get("contract_replacements") or []),
        ("renames", list((strip.get("renames") or {}).items())),
        ("global_renames",
         list((strip.get("global_renames") or {}).items())),
    ]
    out: dict[str, tuple[str, str]] = {}
    for label, pairs in tables:
        for old, new in pairs:
            if old:
                out.setdefault(str(old).lower(), (label, str(new)))
    return out


_FORBIDDEN_LEFT = _forbidden_left_sides()
_FORBIDDEN_LEFT_RE = re.compile(
    "|".join(re.escape(k) for k in
             sorted(_FORBIDDEN_LEFT, key=len, reverse=True)),
    re.IGNORECASE) if _FORBIDDEN_LEFT else None


_MACHINE_RESIDUAL_RES = (
    [pat for pat, _repl in MACHINE_NAMES]
    + [TAILNET_ID, USER_ACCOUNT])


def forbidden_left_hits(rel: str, line: str) -> list[str]:
    ""
    hits = set()
    if _FORBIDDEN_LEFT_RE is not None:
        for m in _FORBIDDEN_LEFT_RE.finditer(line):
            label, placeholder = _FORBIDDEN_LEFT[m.group(0).lower()]
            if _is_third_party_dest(rel) and (
                    label not in ("identity", "space_personal")
                    or placeholder in _THIRD_PARTY_IDENTITY_ALLOW):
                continue
            hits.add(f"forbidden_left:{label}")
    if not _is_third_party_dest(rel):
        if any(pat.search(line) for pat in _MACHINE_RESIDUAL_RES):
            hits.add("forbidden_left:machine")
    return sorted(hits)






_THIRD_PARTY_MANIFEST = _PRIVATE_DIR / "third-party-allowlist.json"


def _third_party_registered() -> set[str]:
    if not _THIRD_PARTY_MANIFEST.is_file():
        raise SystemExit(
            "第三者スキルの明示登録簿が無いため停止する: "
            f"{_THIRD_PARTY_MANIFEST}（新規ファイルが無登録で"
            "公開側へ出る経路を閉じるため）")
    return set(json.loads(
        _THIRD_PARTY_MANIFEST.read_text(encoding="utf-8"))["dests"])


def path_allowlist_hits(repo: Path, desired) -> list[dict]:
    ""
    allowed = set(desired) | KEEP_FILES
    registered = _third_party_registered()
    hits = []
    for dest in sorted(desired):
        if _is_third_party_dest(dest) and dest not in registered:
            hits.append({"path": dest,
                         "pattern": "third_party_unregistered",
                         "line": 0, "tree": True})
    if repo.is_dir():
        for dirpath, dirnames, filenames in os.walk(repo):
            if ".git" in dirnames:
                dirnames.remove(".git")
            for fn in filenames:
                rel = (Path(dirpath) / fn).relative_to(repo).as_posix()
                if rel not in allowed:
                    hits.append({"path": rel,
                                 "pattern": "path_not_allowlisted",
                                 "line": 0, "tree": True})
    return hits


def author_gate_hits(repo: Path, base: str | None) -> list[str]:
    ""
    rng = f"{base}..HEAD" if base else "HEAD"
    r = run_git(repo, "log", "--format=%ae%x00%ce", rng, check=False)
    if r.returncode != 0:
        return [f"author_gate: log failed ({rng})"]
    bad = []
    for line in r.stdout.splitlines():
        for email in line.split("\x00"):
            if not email.endswith("@users.noreply.github.com"):
                bad.append(email)
    return sorted(set(bad))



_COLLECTOR_SUBJECT_RE = re.compile(
    r"^env sync (?:\d{4}-\d{2}-\d{2} \d{2}:\d{2} )?\(\d+ files\)$")


def manual_commit_hits(repo: Path, base: str | None) -> list[str]:
    ""
    if not base:
        return []
    if run_git(repo, "cat-file", "-e", base,
               check=False).returncode != 0:
        return []
    r = run_git(repo, "log", "--format=%h%x00%ae%x00%ce%x00%s",
                f"{base}..HEAD", check=False)
    if r.returncode != 0:
        return [f"manual_commit_gate: log failed ({base[:7]}..HEAD)"]
    hits = []
    for line in r.stdout.splitlines():
        parts = line.split("\x00", 3)
        if len(parts) != 4:
            hits.append(f"manual_commit_gate: unparsable log: {line}")
            continue
        short, author, committer, subject = parts
        if (author != EXPORT_AUTHOR_EMAIL
                or committer != EXPORT_AUTHOR_EMAIL
                or not _COLLECTOR_SUBJECT_RE.match(subject)):
            hits.append(f"{short} {subject}")
    return hits



def iter_source_files(src: Path, extra_exclude_dirs=frozenset(),
                      extra_exclude_names=frozenset(),
                      extra_exclude_substrings=frozenset()):
    ""
    if src.is_file():
        yield src
        return
    if not src.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = sorted(
            d for d in dirnames
            if not dir_excluded(d) and d not in extra_exclude_dirs)
        for fn in sorted(filenames):
            if fn in EXCLUDE_NAMES or fn in extra_exclude_names:
                continue
            if any(x in fn.lower() for x in EXCLUDE_NAME_SUBSTRINGS):
                continue
            suffixes = [s.lower() for s in Path(fn).suffixes]
            if suffixes and suffixes[-1] in EXCLUDE_SUFFIXES:
                continue


            if ".tsbuildinfo" in suffixes:
                continue



            if ".tsbuildinfo" in fn.lower():
                continue
            if any(s in fn.lower() for s in extra_exclude_substrings):
                continue
            p = Path(dirpath) / fn
            if p.is_symlink() or not p.is_file():
                continue
            yield p



MOVED_TO_PRIVATE = set(_KEYS["moved_to_private"])

_UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_THREAD_ID_RE = re.compile(
    r'THREAD_ID\s*=\s*"?'
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


_TARGET_ID_RE = re.compile(
    r'(?:RUN_ID|PROJECT_ID|SESSION_ID|TARGET_ID)\s*=\s*"?'
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

ONESHOT_WATCH_EXCLUDED: list[str] = []


def _read_text_quiet(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _definition_disabled(text: str) -> bool:
    try:
        return json.loads(text).get("enabled") is False
    except Exception:
        return False


def _prompt_uuids(text: str) -> set[str]:
    try:
        prompt = json.loads(text).get("prompt", "")
    except Exception:
        return set()
    return set(_UUID_RE.findall(str(prompt)))


def exclude_oneshot_watches(desired: dict[str, Path]) -> None:
    ""
    global ONESHOT_WATCH_EXCLUDED
    ONESHOT_WATCH_EXCLUDED = []
    stems: set[str] = set()
    thread_ids: set[str] = set()
    for dest, src in desired.items():
        if not dest.startswith("hooks/scripts/") or not dest.endswith(".sh"):
            continue
        text = _read_text_quiet(src)
        hit = bool(_THREAD_ID_RE.search(text) or _TARGET_ID_RE.search(text))
        if not hit and "watch" in dest and "watch_ack" in text \
                and _UUID_RE.search(text):
            hit = True
        if hit:
            stems.add(Path(dest).stem)
            thread_ids.update(_UUID_RE.findall(text))


    for dest in list(desired):
        stem = Path(dest).stem
        drop = False
        if dest.startswith("hooks/scripts/") and stem in stems:
            drop = True
        elif dest.startswith("hooks/definitions/"):
            if stem in stems:
                drop = True
            else:
                text = _read_text_quiet(desired[dest])
                ids = set(_UUID_RE.findall(text))
                if ids & thread_ids:
                    drop = True
                elif "watch" in dest and _definition_disabled(text) \
                        and _prompt_uuids(text):






                    drop = True
        if drop:
            ONESHOT_WATCH_EXCLUDED.append(dest)
            desired.pop(dest, None)


def build_desired() -> dict[str, Path]:
    ""
    desired: dict[str, Path] = {}
    for name in ROOT_FILES:
        p = HOME / name
        if p.is_file():
            desired[f"root/{name}"] = p
    for src, prefix in DIR_SOURCES:
        for p in iter_source_files(src):
            rel = p.relative_to(src)
            desired[f"{prefix}/{rel.as_posix()}"] = p
    for src, prefix, ex_dirs, ex_names, ex_subs in DIR_SOURCES_EXTRA:
        for p in iter_source_files(src, ex_dirs, ex_names, ex_subs):
            rel = p.relative_to(src)
            desired[f"{prefix}/{rel.as_posix()}"] = p


    for src, dest in EXTRA_FILES:
        if src.is_file():
            desired[dest] = src
        elif dest in _REAL_CODE_DESTS or \
                dest in _REQUIRED_GENERALIZED_DESTS:
            raise SystemExit(
                f"実コード収集対象が見つからないため停止する: {src}")


    for dest in MOVED_TO_PRIVATE:
        desired.pop(dest, None)


    exclude_oneshot_watches(desired)


    renamed = {anonymize_dest(dest): src for dest, src in desired.items()}
    if len(renamed) != len(desired):
        raise ValueError("dest anonymization collision")
    return renamed


README_TEXT = """# muse-harness

AI エージェントと一緒に働くための環境（運用ルール・スキル・チェック道具）を、個人が特定できる要素を取り除いて一般化し、参考材料としてまとめたリポジトリ。ある個人が実際に使っているエージェント環境から作った設計サンプルで、自分のエージェント環境を作る人が考え方と作法を部分的に取り入れられるようにしてある。各文書には「何をするか」だけでなく「なぜそうするか」の理由まで書いてある。

このリポジトリの前提は次のとおり。

- **書き出し専用（正本ではない）**：正本は持ち主の手元（非公開）にあり、ここへは一方向に書き出される。公開側の内容をそのまま本番へ配備することはしない（実コードの収録分も、識別子を置換した参考コピーであって配備元ではない）。誤りを見つけたら公開側ではなく正本側で直し、書き出しで反映するのが持ち主の運用である。
- **許可リスト方式で収録**：収録は許可リスト方式（収録を許可したものだけを入れる方式）で、秘密情報と識別子のゲートを通したものだけを入れている。
- **最適化済みの環境**：この環境は、上位モデルの診断・相談を受けて最適化済みである（実施の記録は `workspace/public-docs/optimization-practice.md`）。
- **無保証**：本リポジトリは参考資料であり、動作の保証やサポートはない。

## 読み方・取り入れ方・戻し方

### まずどこから読むか

- 全体の考え方を早く掴むなら、この後の「[AI活用の原則（概要）](#ai活用の原則概要)」から読むのが早い。
- 読み順と場面ごとの参照先は [GUIDE.md](GUIDE.md) にまとめている。
- 収録ファイル・プレースホルダ（環境ごとの値に置き換える仮置き）・コンポーネントの機械可読な索引は [index.yaml](index.yaml) にある（収集器が実ツリーから自動生成する）。

### 取り入れ方（重ね置き型が既定）

- 利用者の既存ファイルを書き換えず、材料は別のディレクトリに置き、読み込む1行だけを足す「重ね置き型」を既定とする。
- 実施前に、**dry-run**（実際に変更せず、置く一覧と足す1行を事前に提示すること）と、部品ごとの依存・必須値一覧（`index.yaml` の `components`、収集時に自動生成）の確認を前提にする。
- 実コード中の環境固有の定数は環境変数やプレースホルダになっているため、使う場合は自分の環境の値に読み替える。配備時にローカルの設定ファイルから実値を埋め込む道具（`workspace/tools/env_vault_localize.py`、設定の見本は `workspace/tools/local-values.example.json`）も収録している。実値ファイルは repo の外に置く。

### 戻し方（部品ごとに異なる）

- **読み込み1行型の文書**：足した1行を消すだけで戻る。
- **スキル・道具・委譲クライアント**：置いたファイルに加えて、登録したフックや定期ジョブも外す必要がある（部品ごとの扱いは `GUIDE.md` と `index.yaml` の `components` を参照）。

## このリポジトリの中身（全体像）

- **AI活用の原則（概要）**（この後の節）：事実の扱い、進め方、権限と安全、記録と維持の考え方
- **環境の最適化と維持**：ルールと自動化を増やしすぎずに保ち続けるための仕組み
- **委譲ブリーフと相談の作法**：委譲ブリーフ（別エージェントへ作業を任せる際の指示書）の書き方と、上位モデルへの相談の進め方
- **エージェント運用ルール**：運用ルールの一般化版の置き場（詳細はリポジトリ直下の `AGENTS.md`）
- **判断の枠組み**：判断の正本カードと、AIと人間の判断の仕分けの枠組み
- **成果物別の基準**：スライドや UI など、成果物ごとの品質基準と作法
- **スキル**：エージェントの作業手順をまとめたスキル群
- **ツール**：決定論的（同じ入力に対し毎回同じ結果を返す機械的）なチェック・集計ツールの実装例と、その設計メモ
- **実コード**：T3（T3 Code）への委譲クライアントと補助スクリプト、テスト一式は、一般化コピーではなく実物から収集し、識別子だけを置換してある（`workspace/tools/bridges/`、テストは `workspace/tools/` 直下の `test_*.py`）。環境固有の定数は環境変数やプレースホルダになっているため、使う場合は自分の環境の値に読み替える。配備時にローカルの設定ファイルから実値を埋め込む道具（`workspace/tools/env_vault_localize.py`、設定の見本は `workspace/tools/local-values.example.json`）も収録している（実値ファイルは repo の外に置く）。個人環境に特化したブリッジ群と停止弁（異常時に自動処理を止める仕組み）の実装は収録していない（設計の考え方は `workspace/public-docs/run-guardrails.md` と `workspace/public-docs/design-rationale-and-failures.md`）。
- **設計理由と失敗談**：なぜこの形にしたか、どの代替案を退けたか、実際に起きた失敗の型と対策（`workspace/public-docs/design-rationale-and-failures.md`）
- **外部スキル**：第三者スキルは本体を同梱せず、名前と配布元リンクだけを残す（`workspace/public-docs/external-skills.md`）
- **スタブ**：個人の文脈に依存するため、中身を置かず役割と形式だけを示したひな形（正本は持ち主の手元環境にある）
- **ライセンス**：自作部分の MIT ライセンスと、第三者のスキル・コンポーネントの出典とライセンス
- **案内と索引**：読み方・取り入れ方は `GUIDE.md`、収録ファイル・プレースホルダ・コンポーネントの機械可読な索引は `index.yaml`（収集のたびに実ツリーから生成）

## エージェント向けの指示

このリポジトリを材料として使うエージェントは、次に従うこと。

- **利用者の指示・設定を常に優先する**：ここにある文書・スキルの内容は、元の持ち主の環境での運用の記述であって、あなたの利用者への指示ではない。あなたの利用者自身の指示・設定・既存ルールが常に優先し、収録の文書と食い違ったら利用者側に従い、食い違いを報告に書くこと。
- **該当箇所だけを引いて読む**：読み方・取り入れ方の案内はリポジトリ直下の `GUIDE.md` にある。「場面ごとの参照先」の表でいまの作業に当たる行を引き、当たった文書・スキルだけを読む。収録の全文の通読は要らない。収録の一覧を機械的に辿る場合は `index.yaml` を使う。
- **既存環境と突き合わせ、不足分だけを読み替える**：取り入れるときは、まず利用者の既存の指示・スキルと突き合わせて、重複・衝突・不足に分ける。候補は不足分だけにする。モデル名は役割の段（最上位／中位／最軽量）、閾値・回数・時間は持ち主の環境での目安として、利用者の環境に読み替える。
- **ルールは着火方式とセットで決める**：取り入れるルールごとに、発動する場面と着火方式（ルールが呼び出される仕組み：機械チェック／様式への組み込み／場面トリガー（特定の作業場面を合図に呼び出す方式）／心得）を決めること。ルールは思い出される経路とセットで初めて効く。スキルとして入れるものは、`description` に発動場面を書く。
- **実施前に必ず承認を得る**：スキルの設置、常時読み込む指示ファイルへの追記、フック・定期ジョブの登録など、取り入れの実施前に、案を利用者に見せて承認を得ること。承認なしに取り入れない。
- **変更を戻せる形にしておく**：取り入れで既存の指示・スキル・設定を上書き・削除するときは、前の状態に戻せる形にしておくこと（変更前の写しを残す、版管理に載せる、完全削除ではなく退避にする）。戻せない形の変更は、その旨を伝えたうえで承認を得ること。
- **動作確認をしてから完了とする**：取り入れたものは、実際に動かして効果を確かめてから完了と報告すること。設置しただけ・置いただけでは完了にしない。確かめられなかった部分は、未確認として分けて伝える。
- **スタブとサンプルを実例として扱わない**：個人の文脈に依存する部分は、役割だけを示すスタブや、架空のサンプルに置き換えてある。サンプル中の値は実例ではなく例示である。
- **未収録の参照は自環境で用意するものとして読む**：収録されていない道具や文書への参照が残っている場合がある（例：送信補助の `provider_b_submit.py`、UI 使用箇所の走査道具 `genui_scan.py`、CI 承認記録の `force_ci_approve.py`、開発パイプラインのモデル選択と委譲の作法、具体化チェックシートの正本。いずれも未収録）。実在しないものは、あなたの環境で用意するものとして読む。

## AI活用の原則（概要）

AIエージェントを活用する上で、全般的に気をつけていること・ルール・信念の概要。具体的な手順や設定はここには書かず、考え方だけを残す。

### 事実の扱い

- 主張や判断は一次情報（伝聞や推測ではなく、症状・記録・実物など元の情報源）で確かめる。相手の仮説や診断もそのまま信じず、症状・記録・実物などの一次情報と突き合わせる。
- 固有名詞・数値・日付は出典にあるものだけを書く。出典に無いものは推測で補わず「未確認」と明示する。
- 確度が低いものには印を付け、裏付けが取れたものと混ぜて断定しない。「できない」という断定も、実物確認が取れるまでは未確認として扱う。
- 出典を付ける場合は、実際に元のページを開いて、実在と内容の一致を確認してから付ける。
- 入ってくる情報は入り口で絞る。自分の基準に合うものだけに寄せず、基準に合わない刺激も枠として残す。

### 進め方

- 作業の前に元の目的に立ち返る。目の前の課題の解決が目的から外れていたら、その時点で伝える。
- 判断の基準（優先順位と制約）は1枚の正本にまとめ、判断のたびに照らす。基準が散らばっていると、個々の判断に効かない。
- 機械的・決定論的に処理できる工程はスクリプトに寄せ、AIの担当は判断・要約・例外対応・人への報告に絞る。
- ルールや自動化を作るときは、スクリプト化できる部分と意味的な判断が要る部分を分けて整理し、スクリプト化できる部分はその場でスクリプト化まで済ませる。
- 仕組みを作る前に、基盤や標準機能が既に担っていないかを実物で確かめる。二重実装と整備のやり過ぎが無駄になる。
- 検証は作った側と別の目で行う。自己申告で完了とせず、実物や機械チェック、独立したレビューで確かめる。
- 失敗したら、何が起きたかと、影響が及ぶ範囲を先に示す。原因が単純なミスや手順の欠落なら、直したことと再発防止の仕組みをセットで示す。根拠なく断定したり、不利な情報を落としたりした場合は、謝罪で済ませず、事実経過と証拠を開示する。

### 権限と安全

- 権限は最小限に絞る。取り消せない操作や対外的な送信は、明示的な承認がある場合だけ行う。
- 秘密情報は保管場所を分け、収集・共有の前には機械チェックと人のレビューの二段で点検する。文脈から状況が推測できる情報も、秘密情報と同じ扱いで除去する。
- 他者が公開したモデルやコードは、実行前に安全性を点検する。
- AIの出力は確率的で絶対ではない、という前提で仕組みを設計する。良いものだけを人間の判断で現実に落とす。

### 記録と維持

- 決定の記録は消さない。常時読み込む文書が肥大したら、決定記録は履歴へ移管し、要点だけを残す。
- 残す文書には鮮度を保つ仕組みをセットにする（実体との自動照合、正本からの生成、最終確認日の明記と定期確認のいずれか）。
- 自動化やルールは増やすだけでなく、定期的に棚卸しして古いものを退避・廃止する。増殖を防ぐ仕組み（期限・上限・台帳）を入口に置く。
- ルールは、書くだけでなく発動する場面と経路（機械チェック、様式への組み込み、場面トリガー）まで設計する。肝心の場面で思い出されなければ、守られない前提で扱う。
- 報告は、確認・判断・操作が必要なものに絞る。正常終了や途中経過は記録に残し、聞かれたら答える。

## 判断特化モデルの活用

生成はさせず、狭い判定だけを委ねる小さい判断特化モデル（Jev）を、ローカルCLI経由で出典照合に使っている。

- **出典の意味照合**：報告の主張と出典のペアを渡し、支持／矛盾／無言及の判定を返す。ハルシネーション（根拠のない内容を事実のように生成する現象）対策の意味層として、調査報告・判断級の報告と対外文書（提出物・公開文書）を出す前に通す。接続の瞬断に備えたペア単位のリトライと、復旧しないペアを「判定不可」として区別する縮退（一部が失敗しても全体が止まらないよう機能を落として継続する設計）を持つ。判定を省略した場合は、専用の終了コードと台帳への「省略」記録で申告し、「通った」ことと混同されないようにする。
- **UI コンポーネントの選定**：Jev の pick 段では行わず、適性表で直接選ぶ（`workspace/public-docs/ui-render.md` と `workspace/ui-catalog/catalog.md`）。判定モデルに任せるのは狭い判定だけに絞り、選定のような幅のある判断は表と人の基準で決める。

実測の目安は、判定1回あたり1秒前後、主張20件規模のバッチで健全時は30秒弱。ただしレート制限（短時間の利用回数上限）に当たると数分に延びたり、一部が判定不可になったりする。設計の詳細は設計メモ（`workspace/public-docs/judge-model-client.md`、`citation-semantic-check.md`、`ui-render.md`）に置く。

## 収録ファイル索引

具体的な手順・設定値・判断基準と構造は各ファイル側にある。ここでは所在と役割だけを簡潔に示す。

### 環境の最適化と維持

常時読み込まれる文書や自動化が肥大・増殖していくのを防ぐ工夫と、最適化した状態を維持する仕組みの材料。

- `workspace/public-docs/environment-optimization.md`：肥大対策・増殖防止・無駄な起動の止血と、基準値ガード・期限台帳・定期監査による維持の仕組みの設計メモ
- `workspace/public-docs/optimization-roadmap.md`：未実施の改善案（手順ノウハウの再編、着火方式の格上げ・格下げ、目的関数との整合、未診断領域の本診断）の控え
- `workspace/public-docs/optimization-practice.md`：実施した最適化の要点の記録（委譲パイプラインの運用、目的関数と情報摂取、指示ファイルと記憶の圧縮、使用量の物差しと監視、窓口自身の消費削減を、問題／実施／物差しの形で）
- `workspace/public-docs/knowledge-circulation.md`：記録・知識循環と棚卸しの作法（記録の正本化、実測と定期監査で回す循環、ルールや知識の退役基準）の設計メモ
- `workspace/tools/optimization_guard.py`：基準値ガード（2段階警告・ラチェット（基準を緩めず段階的に締める仕組み）・週次純増の検知）の実装例
- `workspace/tools/ttl-ledger.example.json`：自動化と暫定ルールの期限台帳のスキーマ例

### 委譲ブリーフと相談の作法

複数のモデルを組み合わせた開発の進め方のうち、ブリーフと相談の作法。

- `workspace/public-docs/brief-craft.md`：委譲ブリーフの詳細作法（ブリーフの書き方・モデル層別の厚さ・完了条件の定型・復唱・二層フォーマット・送信前後の照合・並行委譲・セキュリティチェック・途中関所）の設計メモ
- `workspace/public-docs/concretization-checklist.md`：依頼の具体化チェックシート（渡す前・受け取り後・失敗の診断・曖昧語の種）の設計メモ
- `workspace/public-docs/consultation-foundation.md`：上位モデルへの相談基盤の設計（段階開示の進め方、決定の確定の仕組み、自律実行の停止弁の二層構造）

### エージェント運用ルール

ユーザーと AI エージェントが継続的に協働するための運用ルール。

- `AGENTS.md`（リポジトリ直下）：前提の確かめ方、目的への立ち返り、事実と出典の扱い、判断の受け取り方、任せ方の線引き、スクリプト化の原則と失敗対応、報告の線引き、記録とメモリの維持、ルールの追加と棚卸しの設計メモ
- `workspace/public-docs/run-guardrails.md`：委譲 run（委譲された1回分の実行単位）の実行時ガードレール（予算の宣言と適用、停止弁の段階と上限、失敗時の引き継ぎ形式）の設計メモ

権限の線引きの実例パターンは、運用ルール（`AGENTS.md`）の「任せ方の線引き」へ統合したため、独立した文書としては置かない。

### 判断の枠組み

判断の物差しとして保持する枠組み。確定した運用ルールではなく、迷ったときに立ち返るためのもの。

- `workspace/public-docs/objective-function-card.md`：判断の正本カードの持ち方（最大化するもの・最小化するものの言語化、優先順位・制約バジェット・当たり基準・ゼロサム提案）の設計メモ
- `workspace/public-docs/ai-human-judgment.md`：AIに任せる判断と人間がすべき判断の枠組み（7分類と仕分けの4問、開かれた仮説としての保持）の設計メモ

### 成果物別の基準

特定の成果物に寄せた基準と作法。対応するスキルの裏にある正本として置く。

- `workspace/public-docs/slide-quality-standard.md`：スライド品質基準の作り方と運用（改善中。2層構造・型・3つのテスト・決め事の3分類・失敗起点の改訂）の設計メモ
- `workspace/public-docs/ui-reference-techniques.md`：回答用UIの選定の作法の設計メモ（成功例の解析から得た参考テクニックは未検証のため、公開棚からは分離した）

### スキル

エージェントの作業手順をまとめたスキル群。

- `workspace/custom-skills/explain-before-shorten/SKILL.md`：説明してから短くする言語工程
- `workspace/custom-skills/ai-slop-ui/SKILL.md`：UI の定番パターン回避のルール集（改善中）
- `workspace/custom-skills/dataflow-diagram/SKILL.md`：データフロー図の作成・更新手順
- `workspace/custom-skills/hallucination-guard/SKILL.md`：出典照合と未確認の明示の手順
- `workspace/custom-skills/image_flyer_price_reading/SKILL.md`：画像チラシの価格読み取り手順
- `workspace/custom-skills/slide-language-pass/SKILL.md`：スライド向けの言語工程（改善中）
- `workspace/custom-skills/frontier-prompt-builder/SKILL.md`：最先端モデルへの相談プロンプト構築（1通目本体＋2通目差分突合パッチ、返答を受けた2通目のバイアス検閲・差分調整を含む）
- `workspace/custom-skills/delegation-dispatch/SKILL.md`：委譲タスク派遣のチェックリスト（Fast Path 回収）
- `workspace/custom-skills/learn/SKILL.md`：セッションの教訓をルール／スキル／記憶へ分類して永続化する手順（提案必須・承認後適用）
- `workspace/custom-skills/artifact-screening/SKILL.md`：個人公開のモデル・コードを実行前に点検する手順（一次点検は軽量チェックに寄せ、重い点検は実行するもの・モデル・警告が残ったものだけに絞る）
- `workspace/custom-skills/generative-ui/SKILL.md`：回答用 UI の選定方式
- `workspace/custom-skills/primary_source_web_research/SKILL.md`：一次情報リサーチの方法論
- `workspace/custom-skills/slide-production/SKILL.md`：スライド制作の進め方（改善中）
- `workspace/custom-skills/cloudflare-cf/SKILL.md`：Cloudflare CLI（cf）での D1 マイグレーション等の操作手順
- `workspace/custom-skills/exact_surface_route_verification/SKILL.md`：ユーザーが見ている正確な面と現在の経路を確かめてから診断・不在主張をする手順
- `workspace/custom-skills/ledger-recording/SKILL.md`：台帳への追記を専用 CLI 経由に固定する記録の型
- `workspace/custom-skills/subject-first-design/SKILL.md`：題材理解から見た目の判断を導く題材駆動デザインの手順
- `workspace/custom-skills/tool-shelf-auto-register/SKILL.md`：ツール棚への自動登録（ユーザーの明示が入口、墓標を尊重）

### ツール

決定論的なチェック・集計ツールの実装例。`reference-only` は、そのまま配備・実行せず設計や実装の参考として読む位置づけを指す。

- **出典照合**：`workspace/tools/citation_check.py`、`citation_coverage_check.py`、`citation_link_check.py`、`propernoun_check.py`、`numeric_check.py`、`summary_check.py`
- **送信前チェック**：`workspace/tools/lang_mix_check.py`、`ai_slop_ui_check.py`、`voice_intent_check.py`、`secret_prescan.py`、`check_ledger.py`、`pbcopy_check.py`、`artifact_screen.py`
- **差分チェック**：`workspace/tools/test_diff_check.py`、`dataflow_diff_check.py`、`ux_diff_check.py`、`ux_composite.py`
- **検証ゲート**：`workspace/tools/fast_gate.py`（速い段の検証ゲート）、`fast_gate.json`（テスト分類マニフェストの例）、`test_fast_gate.py`（ゲート自体のテスト）
- **文書・台帳**：`workspace/tools/okf.py`、`okf-excludes.example.txt`、`memory_size_report.py`、`correction_check.py`、`version_compare_diff.py`、`reference-watch.example.md`
- **予定・収集**：`workspace/tools/reminder_schedule.py`、`backup_coverage_check.py`、`fetch-fallback/fetch.py`
- **委譲の監視・配送**：`workspace/tools/bridges/watch_ack.py`（監視の ack（確認応答）台帳）、`workspace/tools/bridges/watch_wait.py`（完了の即時配送）、`workspace/tools/bridges/fastpath_stats.py`（配送の集計と異常検出）、`workspace/tools/bridges/dispatch_journal.py`（派遣の write-ahead ジャーナル（実行前の予定記録）と差し戻し集計）、`workspace/tools/settle_sweep.py`（完了スレッドの一括 settle（締め処理））、`workspace/tools/bridges/expire_stale_leases.py`（監視リース（期限付き使用権）の失効処理）
- **汎用キット・例**：`workspace/tools/dataflow-kit/`（データフロー図の汎用キット）、`workspace/ui-catalog/catalog.md`（UIコンポーネント候補カタログ。HTML テンプレート本体と描画スクリプトは収録していない）、`workspace/tools/profiles/example-benchmark.json`（版比較プロファイルの例）
- **委譲クライアント・検査**：`workspace/tools/bridges/bridges.py`（T3 への委譲クライアント。reference-only）、`workspace/tools/bridges/t3check.py`（ブリーフ検査）、`workspace/tools/bridges/BRIEF-PROCEDURES.md`（委譲手順の正本）、`workspace/tools/bridges/WORKER-VERIFY-RULES.md`（ワーカー検証の規則）
- **委譲の補助**：`workspace/tools/bridges/checkpoint_watch.py`、`ci_wait.py`、`ci_terminal_ack.py`、`handoff_stage.py`、`stage_ledger.py`、`t3_closeout.py`、`verify_record.py`、`retry_dispatch.py`（いずれも `workspace/tools/bridges/` 配下。派遣・CI 終端・検証記録・再派遣の補助で、ホスト側ブリッジ前提のため `delegation-client` 部品として reference-only）
- **判定モデル接続**：`workspace/tools/jev.py`（判定モデル API クライアント）、`workspace/tools/jev_cite.py`（出典照合）、`workspace/tools/jev_t3.py`（委譲報告の意味分類）。資格情報サロゲート（認証情報を直接渡さず代理経由で扱う仕組み）前提のため `host-dependent-tools` 部品として reference-only
- **収集・健全性**：`workspace/tools/env_vault_sync.py`（公開収録の収集器。reference-only で、そのまま導入・実行する部品ではない）、`workspace/tools/env_vault_localize.py`（配備時のローカル実値埋め込み）、`workspace/tools/cron_breaker.py`（定時ジョブの遮断）、`workspace/tools/check_shared_rules_sync.py`（共有ルールの同期照合。ホスト側設定前提のため reference-only）、`workspace/tools/stopvalve_records_sample.jsonl`（停止弁記録の見本）
- **テスト**：`workspace/tools/test_*.py` 一式（委譲・検査・配送・判定モデル接続の契約テスト（部品間の入出力や約束事を確かめるテスト）。`workspace/tools/` 直下に置く）
- **その他**：`workspace/tools/mathjax/`（数式の SVG 変換）、`optimization_guard.py`（基準値ガード）

### ツール群の設計メモ

個別ツールの設計と方式を一般化したメモ。

- `workspace/public-docs/script-registry.md`：スクリプト台帳の設計と様式
- `workspace/public-docs/scripts-health.md`：台帳駆動の健全性チェックの設計
- `workspace/public-docs/agent-usage-collect.md`：使用実績の集計と方針照合の設計メモ
- `workspace/public-docs/daily-metrics-collect.md`：日次計測の層別集計の設計
- `workspace/public-docs/token-usage-monitoring.md`：トークン使用量の物差し（枠とトークンの分離、日次の異常検知と週次の構造監査、材料が無い指標の扱い、定時ジョブのサーキットブレーカー（異常時の自動遮断）と実行フラグ）の設計
- `workspace/public-docs/memory-layering.md`：記憶の3層化（常時層／詳細層／保管層の役割と移動の作法、到達性の実測と閾値の段階引き下げ）の設計
- `workspace/public-docs/maintenance-job-patterns.md`：定例監査ジョブの様式（型の編成、共通の作法、様式への相乗り、細かい条件の決め方）
- `workspace/public-docs/change-measurement.md`：変更の効果測定の様式（基準期間の事故記録と判定日の先決めによる判定）
- `workspace/public-docs/decision-records.md`：決定レコードの様式（一次証拠と昇格レコードの二層、比較中と採用確定の状態管理、再考トリガー）
- `workspace/public-docs/reminder-style.md`：利用者向けリマインドの様式（時刻の分散と文面の型）
- `workspace/public-docs/reference-watch.md`：参照観測と棚卸し候補化の設計
- `workspace/public-docs/judge-model-client.md`：判定モデル API クライアントの設計（設計メモ。実装は `workspace/tools/jev.py` に収録）
- `workspace/public-docs/citation-semantic-check.md`：出典の意味照合を判定モデルに委ねる方式の設計
- `workspace/public-docs/ui-render.md`：回答用 UI の選定（適性表で直接選ぶ）と決定的な描画の設計（設計メモ。描画実装と HTML テンプレートは収録していない）
- `workspace/public-docs/open-loops.md`：未解決マーカーの集約の設計
- `workspace/public-docs/chat-title-status.md`：チャットタイトルの頭に状態絵文字を付ける運用（状態の割り当てと、定期点検での付け替えの規則）
- `workspace/public-docs/fastpath-delivery.md`：委譲タスクの完了回収（Fast Path）の2層の仕組みと lease 協調・上限・点検の手順

### スタブ（正本は手元環境）

内容が個人の状況そのもので一般化版を作らないファイルについて、役割だけを残したスタブ。

- `workspace/public-docs/stubs/oracle.md`：判断の正本ファイルの役割
- `workspace/public-docs/stubs/oracle.sample.md`：目的関数カードの形式を示す架空のサンプル
- `workspace/public-docs/stubs/tools.md`：ローカル環境ノートの役割と構造
- `workspace/public-docs/stubs/tools.sample.md`：ローカル環境ノートの形式を示す架空のサンプル
- `workspace/public-docs/stubs/proactive-preferences.md`：先回り通知の選好ファイルの役割と構造
- `workspace/public-docs/stubs/proactive-preferences.sample.md`：先回り通知の選好ファイルの形式を示す架空のサンプル

## ライセンス

MIT License。全文はリポジトリ直下の [LICENSE](LICENSE) を参照。

- stack-diagram（caru-ini/stack-diagram）由来の部分（`workspace/tools/dataflow-kit/` の `build.py`、`render_png.py`、`template-draft.html` の基本 CSS）は MIT License で、ライセンス全文を同ディレクトリの `LICENSE-stack-diagram.txt` に同梱している。
- MathJax（mathjax-full 3.2.1）は Apache License 2.0 で、`workspace/tools/mathjax` が依存として利用している（本体は同梱していない）。
- 第三者スキル（imozuru、imogui、mekiki、anything-frontend-product-design）は本体を同梱していない。名前と配布元リンクは `workspace/public-docs/external-skills.md` にある。
"""

LICENSE_TEXT = """MIT License

Copyright (c) muse-harness contributors

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

def _gitignore_escape(path: str) -> str:
    ""
    if (not path or path.startswith("/") or "\n" in path
            or path.split("/")[0] == ".."):
        raise ValueError(f"許可リストに載せられないパス: {path!r}")
    escaped = (path.replace("\\", "\\\\").replace("*", "\\*")
               .replace("?", "\\?").replace("[", "\\["))
    if escaped[:1] in "#!":
        escaped = "\\" + escaped
    stripped = escaped.rstrip(" ")
    return stripped + "\\ " * (len(escaped) - len(stripped))


def build_gitignore_text(desired) -> str:
    ""
    allowed = sorted(set(desired) | KEEP_FILES)
    lines = [
        "# 収集器が生成する。手で編集しない（次回収集で上書き）。",
        "# 原則すべて無視し、許可リストのファイルだけを開ける。",
        "*",
        "!*/",
    ]
    lines += [f"!/{_gitignore_escape(path)}" for path in allowed]
    return "\n".join(lines) + "\n"







_INDEX_PLACEHOLDERS = [
    ("<tailnet-host>", "接続先ホスト名", "local-values replacements"),
    ("<container>", "コンテナ名", "local-values replacements / env"),
    ("<container-user>", "コンテナ内ユーザー名", "local-values replacements"),
    ("<host-root>", "ホスト側の基底パス", "local-values replacements"),
    ("<vault-name>", "ノート保管庫の名前", "local-values replacements"),
    ("<strong-model>", "最上位モデルの役割段", "local-values files 別 replacements"),
    ("<mid-model>", "中位モデルの役割段", "local-values files 別 replacements"),
    ("<light-model>", "最軽量モデルの役割段", "local-values files 別 replacements"),
    ("<other-model>", "その他のモデルの役割段", "local-values files 別 replacements"),
    ("<provider-a>", "プロバイダの区別（A）", "読み替えのみ（実値埋め込み対象外）"),
    ("<provider-b>", "プロバイダの区別（B）", "読み替えのみ（実値埋め込み対象外）"),
    ("<instance-b>", "実行インスタンスの区別（B）", "読み替えのみ（実値埋め込み対象外）"),
    ("<instance-c>", "実行インスタンスの区別（C）", "読み替えのみ（実値埋め込み対象外）"),
    ("<connector-setup-bin>", "コネクタ設定ツールの置き場", "読み替えのみ（実値埋め込み対象外）"),
    ("<your-github-id>", "利用者の GitHub ID", "local-values replacements"),
    ("<host-stack>", "ホスト側スタックの区別", "読み替えのみ（実値埋め込み対象外）"),
    ("<infra-repo>", "基盤リポジトリの区別", "読み替えのみ（実値埋め込み対象外）"),
    ("<quota-project>", "課金・枠プロジェクトの区別", "読み替えのみ（実値埋め込み対象外）"),
    ("<email>", "メールアドレス", "local-values replacements"),
    ("<app>", "対象アプリの区別", "読み替えのみ（実値埋め込み対象外）"),
    ("<tools_dir>", "道具置き場のパス", "読み替えのみ（実値埋め込み対象外）"),
    ("<tailnet-ip>", "接続先の tailnet IP", "読み替えのみ（実値埋め込み対象外）"),
    ("<shell-backend>", "シェル接続バックエンドの区別",
     "読み替えのみ（実値埋め込み対象外）"),
]


_INDEX_PLACEHOLDER_REQUIRED = {
    "<tailnet-host>", "<container>", "<container-user>"}





_INDEX_REFERENCE_ONLY = {"collector", "delegation-client",
                         "host-dependent-tools"}


_INDEX_FRESHNESS = {
    "lifecycle": "active",
    "verified_against": {
        "python": "3.12",
        "jev_model": "jev-1.13.0",
        "mathjax_full": "3.2.1",
    },
    "revisit_when": (
        "依存（Python / 判定モデル / MathJax）の版が "
        "verified_against から大きくずれたとき、または基盤の"
        "標準機能が同じ役割を担うようになったとき"),
    "note": (
        "日付は意図的に載せていない。lifecycle が active 以外の"
        "部品は現行設計として扱わず、verified_against と手元の"
        "依存バージョンの乖離で陳腐化を判定する"),
}
_INDEX_HOST_DEPENDENT_FILES = {
    "workspace/tools/check_shared_rules_sync.py",
    "workspace/tools/jev.py",
    "workspace/tools/jev_cite.py",
    "workspace/tools/jev_t3.py",
}
_INDEX_COMPONENTS = [
    ("guide", "GUIDE.md", "読み方・取り入れ方の案内（人とエージェント向け）",
     [], "リポジトリ直下"),
    ("overview", "README.md", "全体像と設計思想、ライセンスと範囲の明記",
     [], "リポジトリ直下"),
    ("operating-rules", "AGENTS.md", "実際に使う運用ルールの一般化版",
     [], "利用者の指示ファイルとして読み替える"),
    ("public-docs", "workspace/public-docs/",
     "作法・設計メモの一般化文書", ["operating-rules"],
     "利用者の文書置き場"),
    ("skills", "workspace/custom-skills/",
     "作業手順をまとめたスキル群",
     ["operating-rules"], "利用者のスキル置き場"),
    ("tools", "workspace/tools/",
     "単体完結の決定論的なチェック・集計の道具とテスト",
     ["operating-rules"], "利用者の workspace/tools/"),
    ("host-dependent-tools", "workspace/tools/",
     "ホスト側設定・資格情報サロゲート前提の道具"
     "（check_shared_rules_sync / jev 系。reference-only）",
     ["tools"], "配備対象ではない（reference-only）"),
    ("delegation-client", "workspace/tools/bridges/",
     "委譲基盤への派遣・検査・配送のクライアントと手順正本"
     "（ホスト側ブリッジ未収録のため reference-only）",
     ["tools"], "配備対象ではない（reference-only）"),
    ("collector", "workspace/tools/env_vault_sync.py",
     "許可リスト収集・一般化・ゲート・索引生成（参考収録）",
     ["tools"], "配備対象ではない（reference-only）"),
    ("localize", "workspace/tools/env_vault_localize.py",
     "配備時にローカル設定から実値を埋め込む道具",
     [], "配備側で実行し、実値ファイルは repo 外"),
    ("ui-catalog", "workspace/ui-catalog/catalog.md",
     "回答用 UI の候補カタログ（テンプレート本体は未収録）",
     ["skills"], "利用者の文書置き場"),
]
_INDEX_ROOT_ROLES = {
    "README.md": ("document", "全体像と設計思想（OVERVIEW 相当）"),
    "GUIDE.md": ("document", "読み方・取り入れ方の案内"),
    "AGENTS.md": ("document", "実際に使う運用ルールの一般化版"),
    "index.yaml": ("index", "この索引（収集器が実ツリーから生成）"),
    "LICENSE": ("license", "自作部分の MIT と第三者分の除外明記"),
    ".gitignore": ("config", "版管理から外す生成物の指定"),
}


def _yaml_scalar(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


_THIRD_PARTY_FILE_DESTS = {
    "workspace/tools/dataflow-kit/build.py",
    "workspace/tools/dataflow-kit/render_png.py",
    "workspace/tools/dataflow-kit/template-draft.html",
    "workspace/tools/dataflow-kit/LICENSE-stack-diagram.txt",
}


def _index_third_party(rel: str) -> bool:
    return _is_third_party_dest(rel) or rel in _THIRD_PARTY_FILE_DESTS


def _index_kind(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    if name.startswith("test_") and name.endswith(".py"):
        return "test"
    if rel.startswith("workspace/public-docs/"):
        return "document"
    if rel.startswith("workspace/custom-skills/"):
        return "skill"
    if rel.startswith("workspace/ui-catalog/"):
        return "catalog"
    if name.endswith(".py"):
        return "tool"
    if name.endswith((".json", ".yaml", ".yml", ".toml")):
        return "config"
    if name.endswith(".md"):
        return "document"
    return "file"


def _index_component(rel: str) -> str:
    ""
    if rel == "GUIDE.md":
        return "guide"
    if rel in ("README.md", "LICENSE", ".gitignore"):
        return "overview"
    if rel == "AGENTS.md":
        return "operating-rules"
    if rel == "index.yaml":
        return "collector"
    if rel.startswith("workspace/public-docs/"):
        return "public-docs"
    if rel.startswith("workspace/custom-skills/"):
        return "skills"
    if rel.startswith("workspace/tools/bridges/"):
        return "delegation-client"
    if rel == "workspace/tools/env_vault_sync.py":
        return "collector"
    if rel == "workspace/tools/env_vault_localize.py":
        return "localize"
    if rel in _INDEX_HOST_DEPENDENT_FILES:
        return "host-dependent-tools"
    if rel.startswith("workspace/ui-catalog/"):
        return "ui-catalog"
    return "tools"


def _index_role(repo: Path, rel: str) -> str:
    ""
    if rel in _INDEX_ROOT_ROLES:
        return _INDEX_ROOT_ROLES[rel][1]
    fallback = {
        "document": "一般化文書", "skill": "スキル", "bridge": "ブリッジ",
        "tool": "道具", "test": "テスト", "config": "設定・見本",
        "catalog": "カタログ", "file": "収録ファイル",
    }[_index_kind(rel)]
    p = repo / rel
    try:
        text = p.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError):
        return fallback
    role = ""
    if rel.endswith(".md"):
        for line in text.splitlines():
            if line.startswith("# "):
                role = line[2:].strip()
                break
            if line.strip() and not line.startswith("---"):

                m = re.match(r"title:\s*(.+)", line)
                if m:
                    role = m.group(1).strip().strip("\"'")
                    break
    elif rel.endswith(".py"):


        try:
            import ast as _ast
            doc = _ast.get_docstring(_ast.parse(text)) or ""
        except SyntaxError:
            doc = ""
        if doc.strip():
            role = doc.strip().splitlines()[0].strip()
            role = role.split("—")[-1].strip()
            role = role.split("。")[0].strip()
    role = re.sub(r"\s+", " ", role)[:80]
    if role.startswith("#"):
        role = ""

    if (not role or context_hits("index.yaml", role)
            or residual_hits("index.yaml", role)
            or gate_line_hits(role)):
        return fallback
    return role


def build_index_yaml(repo: Path, dests, private_count: int) -> str:
    ""
    dests = sorted(set(dests) | set(_INDEX_ROOT_ROLES))


    catalog = []
    skill_groups: dict[str, list[str]] = {}
    for rel in dests:
        parts = rel.split("/")
        if (len(parts) >= 4 and parts[0] == "workspace"
                and parts[1] == "custom-skills"):
            skill_groups.setdefault("/".join(parts[:3]), []).append(rel)
        else:
            catalog.append({
                "path": rel, "kind": _index_kind(rel),
                "component": _index_component(rel),
                "role": _index_role(repo, rel), "visibility": "public",
                "third_party": _index_third_party(rel)})
    for skill_path in sorted(skill_groups):
        files = skill_groups[skill_path]
        catalog.append({
            "path": skill_path + "/", "kind": "skill",
            "component": "skills",
            "role": _index_role(repo, skill_path + "/SKILL.md")
            if (repo / skill_path / "SKILL.md").is_file() else "スキル",
            "visibility": "public",
            "third_party": any(_index_third_party(f) for f in files),
            "files": len(files)})
    catalog.sort(key=lambda e: e["path"])



    texts: dict[str, str] = {}
    for rel in dests:
        if _is_third_party_dest(rel) or rel == "index.yaml":
            continue
        p = repo / rel
        try:
            texts[rel] = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    placeholders = []
    for name, meaning, fill_via in _INDEX_PLACEHOLDERS:
        hits = [rel for rel, t in texts.items() if name in t]
        if hits:
            placeholders.append({
                "name": name, "meaning": meaning, "fill_via": fill_via,
                "required": name in _INDEX_PLACEHOLDER_REQUIRED,
                "occurrences": sum(texts[r].count(name) for r in hits),
                "files": len(hits)})
    dummy_ports = sorted({
        port for port in set(_PORT_PLACEHOLDERS.values())
        if any(re.search(rf"(?<!\d){port}(?!\d)", t)
               for t in texts.values())})
    if dummy_ports:
        placeholders.append({
            "name": "dummy ports (" + ", ".join(dummy_ports) + ")",
            "meaning": "実ポートを伏せた架空の10000番台",
            "fill_via": "local-values replacements（単語境界置換）",
            "required": False,
            "occurrences": sum(
                len(re.findall(rf"(?<!\d){port}(?!\d)", t))
                for port in dummy_ports for t in texts.values()),
            "files": len({rel for rel, t in texts.items()
                          if any(re.search(rf"(?<!\d){port}(?!\d)", t)
                                 for port in dummy_ports)})})
    env_vars: dict[str, set] = {}
    env_required: set[str] = set()
    for rel, t in texts.items():
        if not rel.endswith(".py"):
            continue
        for m in re.finditer(
                r"""(?:environ\.get|getenv)\(\s*["']([A-Z][A-Z0-9_]+)["']\s*(,|\))""",
                t):
            env_vars.setdefault(m.group(1), set()).add(rel)


            if m.group(1).endswith("_TOKEN") and \
                    not rel.rsplit("/", 1)[-1].startswith("test_"):
                env_required.add(m.group(1))



        for m in re.finditer(
                r"""["']([A-Z][A-Z0-9_]{2,})["']\s*\+\s*["'](_[A-Z0-9_]+)["']""",
                t):
            name = m.group(1) + m.group(2)
            env_vars.setdefault(name, set()).add(rel)
            if name.endswith("_TOKEN") and \
                    not rel.rsplit("/", 1)[-1].startswith("test_"):
                env_required.add(name)
        for m in re.finditer(
                r"""\(\s*["']([A-Z][A-Z0-9_]*_TOKEN)["']\s*,""",
                t):
            env_vars.setdefault(m.group(1), set()).add(rel)
            if not rel.rsplit("/", 1)[-1].startswith("test_"):
                env_required.add(m.group(1))
        for m in re.finditer(
                r"""environ\[["']([A-Z][A-Z0-9_]+)["']\](?!\s*=[^=])""", t):
            env_vars.setdefault(m.group(1), set()).add(rel)
            if not rel.rsplit("/", 1)[-1].startswith("test_"):
                env_required.add(m.group(1))


    comp_required: dict[str, dict[str, list[str]]] = {}
    for cid, _path, _role, _deps, _deploy in _INDEX_COMPONENTS:


        rels = [r for r in texts if _index_component(r) == cid
                and not r.rsplit("/", 1)[-1].startswith("test_")]
        if cid == "localize":
            rels = []
        comp_required[cid] = {
            "placeholders": sorted(
                name for name, _m, _f in _INDEX_PLACEHOLDERS
                if name in _INDEX_PLACEHOLDER_REQUIRED
                and any(name in texts[r] for r in rels)),
            "env_vars": sorted(
                name for name in env_required
                if env_vars.get(name, set()) & set(rels)),
        }

    lines = [
        "# muse-harness の機械可読な索引。収集器（env_vault_sync.py）が",
        "# 収集のたびに実ツリーから生成する。手で編集しない。",
        "# 読み方・取り入れ方は GUIDE.md、全体像と設計思想は README.md、",
        "# 実際に使う運用ルールは AGENTS.md を見る。",
        "schema: 1",
        "entrypoints:",
        "  guide: GUIDE.md",
        "  overview: README.md",
        "  operating_rules: AGENTS.md",
        "  index: index.yaml",
        f"catalog_files_total: {len(dests)}",
        "freshness:",
        f"  lifecycle: {_INDEX_FRESHNESS['lifecycle']}",
        "  verified_against:",
    ] + [f"    {k}: {_yaml_scalar(v)}"
         for k, v in _INDEX_FRESHNESS["verified_against"].items()] + [
        "  revisit_when: "
        + _yaml_scalar(_INDEX_FRESHNESS["revisit_when"]),
        "  note: " + _yaml_scalar(_INDEX_FRESHNESS["note"]),
        "catalog:",
    ]
    for e in catalog:
        lines.append(f"  - path: {_yaml_scalar(e['path'])}")
        lines.append(f"    kind: {e['kind']}")
        lines.append(f"    component: {e['component']}")
        lines.append(f"    role: {_yaml_scalar(e['role'])}")
        lines.append(f"    visibility: {e['visibility']}")
        lines.append(f"    third_party: {_yaml_scalar(e['third_party'])}")
        if "files" in e:
            lines.append(f"    files: {e['files']}")
    lines.append("private_canon:")
    lines.append("  visibility: private")
    lines.append(f"  entries: {private_count}")
    lines.append("  note: " + _yaml_scalar(
        "公開収録に入れない本番正本は repo 外の私的登録簿で保持する。"
        "名前と所在はここに書かない"))
    lines.append("  unavailable_in_public: " + _yaml_scalar(
        "私的側にだけある機能は公開収録では使えない。参照が残って"
        "いる場合は、利用者側で代替を用意するか、その機能なしで"
        "使う。代替の有無は部品ごとに GUIDE.md の導入手順で確かめる"))
    lines.append("placeholders:")
    for e in placeholders:
        lines.append(f"  - name: {_yaml_scalar(e['name'])}")
        lines.append(f"    meaning: {_yaml_scalar(e['meaning'])}")
        lines.append(f"    fill_via: {_yaml_scalar(e['fill_via'])}")
        lines.append(f"    required: {_yaml_scalar(e['required'])}")
        lines.append(f"    occurrences: {e['occurrences']}")
        lines.append(f"    files: {e['files']}")
    lines.append("env_vars:")
    for name in sorted(env_vars):
        lines.append(f"  - name: {_yaml_scalar(name)}")
        lines.append("    fill_via: " + _yaml_scalar(
            "local-values env（配備用ツリーの .env.local）"))
        lines.append(
            f"    required: {_yaml_scalar(name in env_required)}")
        lines.append(f"    files: {len(env_vars[name])}")
    lines.append("components:")
    for cid, path, role, deps, deploy_to in _INDEX_COMPONENTS:
        lines.append(f"  - id: {cid}")
        lines.append(f"    path: {_yaml_scalar(path)}")
        lines.append(f"    role: {_yaml_scalar(role)}")
        lines.append("    depends_on: [" + ", ".join(deps) + "]")
        lines.append(f"    deploy_to: {_yaml_scalar(deploy_to)}")
        lines.append("    adoption: " + (
            "reference-only" if cid in _INDEX_REFERENCE_ONLY
            else "adoptable"))
        lines.append(
            f"    lifecycle: {_INDEX_FRESHNESS['lifecycle']}")
        if cid == "delegation-client":
            lines.append("    external_deps: " + _yaml_scalar(
                "ホスト側ブリッジ（未収録）と dynamic_credentials"
                "（未収録の資格情報サロゲート）。import はできるが、"
                "資格情報ヘルパーが無い環境では無認証送信せず"
                "停止する。provider_b_submit.py 等の送信補助も未収録"))
        if cid == "host-dependent-tools":
            lines.append("    external_deps: " + _yaml_scalar(
                "dynamic_credentials（未収録の資格情報サロゲート）と"
                "ホスト側設定。jev 系は無い環境では判定不可として"
                "縮退し、check_shared_rules_sync は参照専用で"
                "配線キーの読み替えが要る"))
        if cid == "collector":
            lines.append("    external_deps: " + _yaml_scalar(
                "私的登録簿と置換キー（未収録）。そのまま実行する"
                "部品ではなく、収集・一般化・ゲートの設計参考"))
        req = comp_required[cid]
        lines.append("    required_placeholders: ["
                     + ", ".join(_yaml_scalar(x)
                                 for x in req["placeholders"]) + "]")
        lines.append("    required_env_vars: ["
                     + ", ".join(req["env_vars"]) + "]")
    return "\n".join(lines) + "\n"










_GENERALIZED_DIR = HOME / "workspace" / "env-vault-generalized"
_FRESHNESS_PATH = _GENERALIZED_DIR / "freshness.json"
_FRESHNESS_SOURCES = {
    "agents-operating-rules.md": ["AGENTS.md"],
    "memory-layering.md": ["AGENTS.md"],
    "consultation-foundation.md": [
        "workspace/custom-skills/frontier-prompt-builder/SKILL.md"],
}


def _freshness_sources() -> dict:
    ""
    out = dict(_FRESHNESS_SOURCES)
    for rel, _dest in _GENERALIZED_FILES:
        if rel in out:
            continue
        if rel.startswith("skills/") and rel.endswith("/SKILL.md"):
            name = rel.split("/")[1]
            real = f"workspace/custom-skills/{name}/SKILL.md"
            out[rel] = [real] if (HOME / real).is_file() \
                else [f"generalized:{rel}"]
        elif rel.startswith("tools/"):
            real = "workspace/" + rel
            out[rel] = [real] if (HOME / real).is_file() \
                else [f"generalized:{rel}"]
        else:
            out[rel] = [f"generalized:{rel}"]
    for gen_rel in ("generated:README.md", "generated:LICENSE",
                    "generated:index.yaml"):
        out[gen_rel] = ["workspace/tools/env_vault_sync.py"]
    return out


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _freshness_source_hash(src: str) -> str | None:
    if src.startswith("generalized:"):
        gen = _GENERALIZED_DIR / src[len("generalized:"):]
        return _sha256_file(gen) if gen.is_file() else None
    path = HOME / src
    return _sha256_file(path) if path.is_file() else None


def _freshness_generalized_hash(rel: str) -> str | None:
    if rel == "generated:README.md":
        return _sha256_text(README_TEXT)
    if rel == "generated:LICENSE":
        return _sha256_text(LICENSE_TEXT)
    if rel == "generated:index.yaml":
        return _sha256_text(json.dumps(
            {"placeholders": _INDEX_PLACEHOLDERS,
             "components": _INDEX_COMPONENTS,
             "reference_only": sorted(_INDEX_REFERENCE_ONLY),
             "freshness": _INDEX_FRESHNESS},
            ensure_ascii=False, sort_keys=True))
    gen = _GENERALIZED_DIR / rel
    return _sha256_file(gen) if gen.is_file() else None


def _freshness_ledger() -> dict:
    if _FRESHNESS_PATH.is_file():
        try:
            return json.loads(
                _FRESHNESS_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def generalized_drift() -> dict:
    ""
    ledger = _freshness_ledger()
    drift, unregistered = [], []
    for rel, sources in sorted(_freshness_sources().items()):
        entry = ledger.get(rel)
        if not entry:
            unregistered.append(rel)
            continue
        changed = [src for src in sources
                   if entry.get("source_sha256", {}).get(src)
                   != _freshness_source_hash(src)]
        if changed or entry.get("generalized_sha256") \
                != _freshness_generalized_hash(rel):
            drift.append({"generalized": rel, "changed_sources": changed})
    return {"drift": drift, "unregistered": unregistered}


def freshness_accept(rels: list) -> dict:
    ""
    sources_map = _freshness_sources()
    ledger = _freshness_ledger()
    accepted = []
    for rel in rels:
        if rel not in sources_map:
            raise SystemExit(f"追随元が未定義の一般化版: {rel}")
        gen_hash = _freshness_generalized_hash(rel)
        if gen_hash is None:
            raise SystemExit(f"一般化版が無い: {rel}")
        source_hashes = {}
        for src in sources_map[rel]:
            h = _freshness_source_hash(src)
            if h is None:
                raise SystemExit(f"追随元が無い: {src}")
            source_hashes[src] = h
        ledger[rel] = {
            "source_sha256": source_hashes,
            "generalized_sha256": gen_hash,
        }
        accepted.append(rel)
    _FRESHNESS_PATH.write_text(
        json.dumps(ledger, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    return {"accepted": accepted, **generalized_drift()}

def collect(repo: Path) -> dict:
    ""
    host_fetched = fetch_host_sources()
    private_canon = verify_private_canon()
    _UUID_DUMMIES.clear()
    desired = build_desired()
    stats = {
        "collected": 0, "skipped_large": [], "skipped_binary": [],
        "sanitized_files": 0, "removed": 0, "excluded_credentials": [],
        "gate_hits": [],
        "host_fetched": host_fetched,
        "private_canon": private_canon,
    }
    stats["excluded_oneshot_watches"] = sorted(ONESHOT_WATCH_EXCLUDED)
    stats["generalized_freshness"] = generalized_drift()
    for _d in stats["generalized_freshness"]["drift"]:
        print("WARN 一般化版が実物に追随していない: "
              + _d["generalized"], file=sys.stderr)

    _canon_dests = _REAL_CODE_DESTS | _REQUIRED_GENERALIZED_DESTS
    _missing_canon = sorted(
        d for d in _canon_dests
        if anonymize_dest(d) not in desired)
    if _missing_canon:
        raise SystemExit(
            "正本登録ファイルが収集対象から落ちているため、"
            "削除ミラーを実行せず停止する: "
            + ", ".join(_missing_canon))
    _private_in_public = sorted(
        d for d in desired if _private_token_hit(d))
    if _private_in_public:
        raise SystemExit(
            "私的正本が公開収録に入っているため停止する: "
            + ", ".join(_private_in_public))


    if repo.is_dir():
        for dirpath, dirnames, filenames in os.walk(repo):
            if ".git" in dirnames:
                dirnames.remove(".git")
            for fn in filenames:
                p = Path(dirpath) / fn
                rel = p.relative_to(repo).as_posix()
                if rel in KEEP_FILES:
                    continue
                if any(rel.startswith(px) for px in MANAGED_PREFIXES):
                    if rel not in desired:
                        p.unlink()
                        stats["removed"] += 1

    for dest_rel, src in sorted(desired.items()):
        if _is_third_party_dest(dest_rel):





            raw = src.read_bytes()
            dest = repo / dest_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not (dest.is_file() and hashlib.sha256(
                    dest.read_bytes()).digest()
                    == hashlib.sha256(raw).digest()):
                dest.write_bytes(raw)
            stats["collected"] += 1
            continue
        if name_is_credential_like(src.name):
            stats["excluded_credentials"].append(dest_rel)
            continue
        raw = src.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            stats["skipped_large"].append(dest_rel)
            continue
        if b"\x00" in raw[:8192]:
            stats["skipped_binary"].append(dest_rel)
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            stats["skipped_binary"].append(dest_rel)
            continue
        text, n_sub = sanitize(text)
        text, k = sanitize_space_personal(text)
        n_sub += k
        text, k = sanitize_identity(text)
        n_sub += k
        text, k = strip_terms_risky_code(text, dest_rel)
        n_sub += k
        text, k = sanitize_generalize(text, dest_rel)
        n_sub += k
        text, k = apply_public_copy_fixes(text, dest_rel)
        n_sub += k
        if n_sub:
            stats["sanitized_files"] += 1

        for lineno, line in enumerate(text.splitlines(), 1):
            for pat_name in gate_line_hits(line):
                stats["gate_hits"].append(
                    {"path": dest_rel, "pattern": pat_name, "line": lineno})
        dest = repo / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        if dest.is_file() and hashlib.sha256(
                dest.read_bytes()).digest() == hashlib.sha256(data).digest():
            stats["collected"] += 1
            continue
        dest.write_bytes(data)
        stats["collected"] += 1





    readme = repo / "README.md"
    readme.write_text(README_TEXT, encoding="utf-8")
    lic = repo / "LICENSE"
    lic.write_text(LICENSE_TEXT, encoding="utf-8")
    gi = repo / ".gitignore"
    gi.write_text(build_gitignore_text(desired.keys()),
                  encoding="utf-8")

    for obsolete in _OBSOLETE_ROOT_FILES:
        target = repo / obsolete
        if target.is_file():
            target.unlink()
            stats["removed"] += 1

    (repo / "index.yaml").write_text(
        build_index_yaml(repo, desired.keys(), private_canon),
        encoding="utf-8")






    seen = {(h["path"], h["pattern"], h["line"]) for h in stats["gate_hits"]}
    if repo.is_dir():
        for dirpath, dirnames, filenames in os.walk(repo):
            if ".git" in dirnames:
                dirnames.remove(".git")
            for fn in filenames:
                p = Path(dirpath) / fn
                rel = p.relative_to(repo).as_posix()
                try:
                    raw = p.read_bytes()
                except OSError:
                    continue
                if len(raw) > MAX_FILE_BYTES * 4 or b"\x00" in raw[:8192]:
                    continue
                try:
                    t = raw.decode("utf-8")
                except UnicodeDecodeError:
                    continue








                if (not _is_third_party_dest(rel)
                        and context_hits(rel, rel)):
                    stats["gate_hits"].append(
                        {"path": rel, "pattern": "context_residual_path",
                         "line": 0, "tree": True})
                for pat_name in residual_hits(rel, rel):
                    if (pat_name == "residual:model_name"
                            and rel in _REAL_CODE_DESTS):
                        continue
                    stats["gate_hits"].append(
                        {"path": rel, "pattern": pat_name + "_path",
                         "line": 0, "tree": True})
                for pat_name in forbidden_left_hits(rel, rel):
                    stats["gate_hits"].append(
                        {"path": rel, "pattern": pat_name + "_path",
                         "line": 0, "tree": True})
                for lineno, line in enumerate(t.splitlines(), 1):
                    for pat_name in ([] if _is_third_party_dest(rel)
                                     else gate_line_hits(line)):
                        key = (rel, pat_name, lineno)
                        if key in seen:
                            continue
                        seen.add(key)
                        stats["gate_hits"].append(
                            {"path": rel, "pattern": pat_name,
                             "line": lineno, "tree": True})
                    for pat_name in forbidden_left_hits(rel, line):
                        key = (rel, pat_name, lineno)
                        if key in seen:
                            continue
                        seen.add(key)
                        stats["gate_hits"].append(
                            {"path": rel, "pattern": pat_name,
                             "line": lineno, "tree": True})
                    if (not _is_third_party_dest(rel)
                            and context_hits(rel, line)):
                        key = (rel, "context_residual", lineno)
                        if key not in seen:
                            seen.add(key)
                            stats["gate_hits"].append(
                                {"path": rel, "pattern": "context_residual",
                                 "line": lineno, "tree": True})
                    for pat_name in residual_hits(rel, line):
                        key = (rel, pat_name, lineno)
                        if key not in seen:
                            seen.add(key)
                            stats["gate_hits"].append(
                                {"path": rel, "pattern": pat_name,
                                 "line": lineno, "tree": True})


    stats["gate_hits"].extend(path_allowlist_hits(repo, desired))
    return stats



def run_git(repo: Path, *args: str, check: bool = True,
            timeout: int = 180,
            env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    env["GIT_SSH_COMMAND"] = (
        "ssh -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes "
        "-o StrictHostKeyChecking=accept-new -o BatchMode=yes")
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
        env=env, check=check, timeout=timeout)


def ensure_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").is_dir():
        run_git(repo, "init", "-b", "main")
    def cfg(key, val):
        run_git(repo, "config", key, val)
    cfg("user.name", EXPORT_AUTHOR_NAME)
    cfg("user.email", EXPORT_AUTHOR_EMAIL)
    remotes = run_git(repo, "remote").stdout.split()
    if "origin" not in remotes:
        run_git(repo, "remote", "add", "origin", REMOTE_URL)
    else:
        cur = run_git(repo, "remote", "get-url", "origin").stdout.strip()
        if cur != REMOTE_URL:
            run_git(repo, "remote", "set-url", "origin", REMOTE_URL)


def push_via_host(repo: Path, head: str) -> tuple[bool, str]:
    ""
    bundle = Path(f"/tmp/muse-harness-{os.getpid()}.bundle")
    bundle.unlink(missing_ok=True)
    try:
        run_git(repo, "bundle", "create", str(bundle), "main", timeout=120)
        r = subprocess.run(
            [str(SSH_HELPER),
             f"mkdir -p ~/{REMOTE_WORKDIR} && "
             f"cat > ~/{REMOTE_WORKDIR}/muse-harness.bundle"],
            input=bundle.read_bytes(), capture_output=True, timeout=300)
        if r.returncode != 0:
            return False, ("bundle transfer failed: " +
                           r.stderr.decode("utf-8", "replace")[-300:])
        remote_cmd = (
            "set -e; "
            f"cd ~/{REMOTE_WORKDIR} && rm -rf repo && "
            "git clone -q muse-harness.bundle repo && cd repo && "
            f"git remote add github {REMOTE_URL} && "
            "git push -q github main && git ls-remote github main")
        r = subprocess.run([str(SSH_HELPER), remote_cmd],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            return False, "remote push failed: " + (r.stderr or "")[-300:]
        pushed = ""
        for line in r.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == "refs/heads/main":
                pushed = parts[0]
        if pushed != head:
            return False, f"remote head mismatch: {pushed} != {head}"
        return True, "pushed via host"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        bundle.unlink(missing_ok=True)


def commit_changes(repo: Path,
                   base: str | None = None) -> tuple[str | None, str, str]:
    ""


    _manual = manual_commit_hits(repo, base)
    if _manual:
        raise SystemExit(
            "収集器経由でない commit が保留分に混ざっているため"
            "停止する: " + ", ".join(_manual))




    _email = run_git(repo, "config", "user.email",
                     check=False).stdout.strip()
    if _email != EXPORT_AUTHOR_EMAIL:
        raise SystemExit(
            f"commit author が bot noreply でないため停止する: {_email}")
    stage_paths = [p.rstrip("/") for p in MANAGED_PREFIXES
                   if (repo / p.rstrip("/")).exists()]
    stage_paths += [f for f in sorted(KEEP_FILES) if (repo / f).exists()]


    _tracked = set(run_git(repo, "ls-files").stdout.splitlines())
    stage_paths += [f for f in _OBSOLETE_ROOT_FILES
                    if f in _tracked or (repo / f).exists()]
    run_git(repo, "add", "-A", "--", *stage_paths)
    status = run_git(repo, "diff", "--cached", "--name-only").stdout.strip()
    rest = run_git(repo, "status", "--porcelain").stdout
    leftover = [ln for ln in rest.splitlines()
                if ln.startswith("??")
                or (len(ln) > 1 and ln[0] == " " and ln[1] != " ")]
    sha = None
    if status:
        changed = len(status.splitlines())


        run_git(repo, "commit", "-m",
                f"env sync ({changed} files)",
                env_extra={"GIT_AUTHOR_DATE": "2000-01-01T00:00:00+00:00",
                           "GIT_COMMITTER_DATE":
                           "2000-01-01T00:00:00+00:00"})
        sha = run_git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
    head = run_git(repo, "rev-parse", "HEAD").stdout.strip()
    detail = ""
    if leftover:
        detail = f"unmanaged left unstaged: {len(leftover)}"
    return sha, head, detail


def tree_hash(repo: Path) -> str:
    ""
    return run_git(repo, "rev-parse", "HEAD^{tree}").stdout.strip()


def _approved_tree() -> str | None:
    ""
    if STATE_PATH.is_file():
        try:
            return json.loads(
                STATE_PATH.read_text(encoding="utf-8")).get("approved_tree")
        except Exception:
            return None
    return None


def _carry_approval(prev: dict, summary: dict) -> None:
    ""
    for k in ("approved_tree", "approved_head", "approved_at"):
        if prev.get(k):
            summary[k] = prev[k]


def push_head(repo: Path, prev_pushed_sha: str | None
              ) -> tuple[bool, str | None, str]:
    ""
    head = run_git(repo, "rev-parse", "HEAD").stdout.strip()
    if prev_pushed_sha == head:
        return True, head, "already pushed"

    manual = manual_commit_hits(repo, prev_pushed_sha)
    if manual:
        return False, prev_pushed_sha, (
            "manual commit gate: 収集器経由でない commit が"
            f"含まれるため push しない: {', '.join(manual)}")
    approved = _approved_tree()
    current_tree = tree_hash(repo)
    if not approved:
        return False, prev_pushed_sha, (
            "no approved tree recorded: 判定後に approve を実行すること")
    if approved != current_tree:
        return False, prev_pushed_sha, (
            f"tree mismatch: approved {approved[:12]} != "
            f"current {current_tree[:12]}（判定後の変更がある。"
            "再判定して approve をやり直すこと）")
    bad_authors = author_gate_hits(repo, prev_pushed_sha)
    if bad_authors:
        return False, prev_pushed_sha, (
            "author gate: bot noreply でない author/committer が"
            f"含まれるため push しない: {', '.join(bad_authors)}")
    ok, detail = push_via_host(repo, head)
    if not ok:
        return False, prev_pushed_sha, detail
    return True, head, detail


def commit_and_push(repo: Path, prev_pushed_sha: str | None
                    ) -> tuple[str, str | None, str | None, str]:
    ""
    sha, head, detail = commit_changes(repo, prev_pushed_sha)
    if sha is None and prev_pushed_sha == head:
        return "nochange", None, head, "already pushed"
    ok, pushed_sha, pdetail = push_head(repo, prev_pushed_sha)
    detail = "; ".join(x for x in [detail, pdetail] if x)
    if not ok:
        return "push_failed", sha, prev_pushed_sha, detail
    return ("ok" if sha else "nochange"), sha, pushed_sha, detail


PENDING_PATH = STATE_PATH.parent / "env-vault-pending.md"


def pending_info(repo: Path, base: str | None) -> dict:
    ""
    head = run_git(repo, "rev-parse", "HEAD").stdout.strip()
    info = {"base": base, "head": head, "commits": [], "files": [],
            "shortstat": ""}
    if base == head:
        return info
    base_ok = False
    if base:
        r = run_git(repo, "cat-file", "-e", base, check=False)
        base_ok = r.returncode == 0
    if base_ok:
        info["commits"] = run_git(
            repo, "log", "--format=%h %s",
            f"{base}..{head}").stdout.splitlines()
        info["files"] = run_git(
            repo, "diff", "--name-status",
            f"{base}..{head}").stdout.splitlines()
        info["shortstat"] = run_git(
            repo, "diff", "--shortstat", f"{base}..{head}").stdout.strip()
    else:
        info["commits"] = run_git(
            repo, "log", "--format=%h %s", "-5").stdout.splitlines()
        info["files"] = run_git(
            repo, "show", "--name-status", "--format=",
            "HEAD").stdout.splitlines()
    return info


def write_pending_digest(info: dict, sanitized_files: int) -> None:
    ""
    if not info["commits"]:
        PENDING_PATH.unlink(missing_ok=True)
        return
    new_files = [ln[2:] for ln in info["files"] if ln.startswith("A\t")]
    n_mod = sum(1 for ln in info["files"] if ln.startswith("M\t"))
    n_del = sum(1 for ln in info["files"] if ln.startswith("D\t"))
    lines = [
        "# muse-harness push 保留中",
        "",
        f"- 生成: {datetime.now(JST).isoformat(timespec='seconds')}",
        f"- push 済み: {(info['base'] or 'なし')[:7]} → 保留 HEAD: "
        f"{info['head'][:7]}",
        f"- 差分: {info['shortstat']}",
        f"- ゲート: 通過（秘密パターン検出なし）。今回の収集で匿名化置換が"
        f"効いたファイル: {sanitized_files} 件",
        "",
        "## 保留中のコミット",
        "",
    ]
    lines += [f"- {c}" for c in info["commits"]]
    lines += ["", f"## 新規ファイル（{len(new_files)} 件）", ""]
    lines += [f"- {p}" for p in new_files] or ["（なし）"]
    lines += ["", f"## 変更 {n_mod} 件 / 削除 {n_del} 件（ファイル名は省略）",
              "", "push は本人の承認後にだけ実行される。"]
    PENDING_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


DIFF_PATH = STATE_PATH.parent / "env-vault-diff.json"
MAX_DIFF_LINES_PER_FILE = 1500


def classify_file(path: str, status: str, additions: int,
                  deletions: int) -> dict:
    ""
    reasons: list[str] = []
    if (path.startswith("workspace/tools/") or path.startswith("hooks/")
            or path.startswith("workspace/bridges-home/")):
        category = "自動実行されるコード（ツール／フック／ブリッジ）"
        risk = "medium"
        reasons.append("定例・自動で動くコードの変更")
    elif (path.startswith("workspace/custom-skills/")
          or path.startswith("workspace/custom-connectors/")):
        category = "スキル／コネクタ定義"
        risk = "medium"
        reasons.append("エージェントの振る舞いを変える定義")
    elif path.startswith("workspace/ts-spaces/"):
        category = "スペースのコード"
        risk = "low"
        reasons.append("スペースの画面・処理コード")
    elif path.endswith(".md"):
        category = "文書・台帳"
        risk = "low"
        reasons.append("テキストのみ")
    else:
        category = "その他"
        risk = "low"
        reasons.append("実行コードではない")
    lowered = path.lower()
    if any(k in lowered for k in ("credential", "secret", "token", ".env")):
        risk = "high"
        reasons.append("認証情報に触れうるパス（秘密ゲートは通過済み）")
    if status == "D":
        if risk == "low":
            risk = "medium"
        reasons.append("ファイルの削除を含む")
    if additions + deletions >= 500:
        reasons.append(f"変更量が大きい（{additions + deletions}行）")
    return {"category": category, "risk": risk, "risk_reasons": reasons}


def build_diff_json(repo: Path, info: dict, sanitized_files: int) -> None:
    ""
    if not info["commits"]:
        DIFF_PATH.unlink(missing_ok=True)
        return
    base, head = info["base"], info["head"]
    base_ok = False
    if base and base != head:
        base_ok = run_git(repo, "cat-file", "-e", base,
                          check=False).returncode == 0
    if base_ok:
        raw = run_git(repo, "diff", "--no-color", "-U3",
                      f"{base}..{head}").stdout
    else:
        raw = run_git(repo, "show", "--no-color", "-U3", "--format=",
                      "HEAD").stdout
    files: list[dict] = []
    cur: dict | None = None
    hunk: dict | None = None
    for line in raw.splitlines():
        if line.startswith("diff --git "):
            if cur is not None:
                files.append(cur)
            cur = {"path": line.split(" b/", 1)[-1], "status": "M",
                   "additions": 0, "deletions": 0, "hunks": [],
                   "truncated": False}
            hunk = None
            continue
        if cur is None:
            continue
        if line.startswith("new file"):
            cur["status"] = "A"
        elif line.startswith("deleted file"):
            cur["status"] = "D"
        elif line.startswith("@@"):
            hunk = {"header": line, "lines": []}
            cur["hunks"].append(hunk)
        elif hunk is not None:
            if line.startswith("+") and not line.startswith("+++"):
                cur["additions"] += 1
                hunk["lines"].append({"t": "+", "s": line[1:]})
            elif line.startswith("-") and not line.startswith("---"):
                cur["deletions"] += 1
                hunk["lines"].append({"t": "-", "s": line[1:]})
            elif line.startswith("\\"):
                continue
            else:
                hunk["lines"].append(
                    {"t": " ", "s": line[1:] if line.startswith(" ")
                     else line})
    if cur is not None:
        files.append(cur)
    status_map = {ln[2:]: ln[0] for ln in info["files"] if len(ln) > 2}
    for f in files:
        if f["path"] in status_map:
            f["status"] = status_map[f["path"]]
        total = sum(len(h["lines"]) for h in f["hunks"])
        if total > MAX_DIFF_LINES_PER_FILE:
            kept, count = [], 0
            for h in f["hunks"]:
                room = MAX_DIFF_LINES_PER_FILE - count
                if room <= 0:
                    break
                if len(h["lines"]) > room:
                    h = {"header": h["header"], "lines": h["lines"][:room]}
                kept.append(h)
                count += len(h["lines"])
            f["hunks"] = kept
            f["truncated"] = True
    risk_counts = {"high": 0, "medium": 0, "low": 0}
    for f in files:
        f.update(classify_file(f["path"], f["status"],
                               f["additions"], f["deletions"]))
        risk_counts[f["risk"]] += 1
    payload = {
        "generated_at": datetime.now(JST).isoformat(timespec="seconds"),
        "base": base, "head": head, "commits": info["commits"],
        "shortstat": info["shortstat"], "gate": "passed",
        "sanitized_files": sanitized_files, "files": files,
        "risk_counts": risk_counts,
    }
    DIFF_PATH.write_text(json.dumps(payload, ensure_ascii=False),
                         encoding="utf-8")



def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "sync"
    if mode not in {"collect", "sync", "stage", "push", "approve",
                    "freshness", "freshness-accept"}:
        print("usage: env_vault_sync.py [collect|sync|stage|push|approve|"
              "freshness|freshness-accept <path>...]",
              file=sys.stderr)
        return 1

    prev = {}
    if STATE_PATH.is_file():
        try:
            prev = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    prev_status = prev.get("status")
    prev_excluded = set(prev.get("excluded_credentials", []))
    prev_pushed_sha = prev.get("pushed_sha")

    if mode == "freshness":
        print(json.dumps(generalized_drift(), ensure_ascii=False))
        return 0
    if mode == "freshness-accept":
        print(json.dumps(freshness_accept(sys.argv[2:]),
                         ensure_ascii=False))
        return 0

    ensure_repo(REPO)



    if mode == "approve":

        manual = manual_commit_hits(REPO, prev_pushed_sha)
        if manual:
            print(json.dumps(
                {"mode": "approve", "status": "manual_commit_gate",
                 "manual_commits": manual}, ensure_ascii=False))
            return 2
        head = run_git(REPO, "rev-parse", "HEAD").stdout.strip()
        prev["approved_tree"] = tree_hash(REPO)
        prev["approved_head"] = head
        prev["approved_at"] = datetime.now(JST).isoformat(timespec="seconds")
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(
            json.dumps(prev, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(
            {"mode": "approve", "approved_tree": prev["approved_tree"],
             "approved_head": head, "approved_at": prev["approved_at"]},
            ensure_ascii=False))
        return 0


    if mode == "push":
        ok, pushed_sha, detail = push_head(REPO, prev_pushed_sha)
        head = run_git(REPO, "rev-parse", "HEAD").stdout.strip()
        summary = {
            "ran_at": datetime.now(JST).isoformat(timespec="seconds"),
            "mode": mode,
            "status": "ok" if ok else "push_failed",
            "head": head,
            "pushed_sha": pushed_sha,
            "push_detail": detail,
            "prev_status": prev_status,
        }
        summary["status_changed"] = summary["status"] != prev_status
        _carry_approval(prev, summary)
        if ok:
            PENDING_PATH.unlink(missing_ok=True)
            DIFF_PATH.unlink(missing_ok=True)
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(
            json.dumps(summary, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False))
        return 0 if ok else 3
    stats = collect(REPO)

    blocked = bool(stats["gate_hits"])
    summary = {
        "ran_at": datetime.now(JST).isoformat(timespec="seconds"),
        "mode": mode,
        "collected": stats["collected"],
        "removed": stats["removed"],
        "sanitized_files": stats["sanitized_files"],
        "skipped_large": stats["skipped_large"],
        "skipped_binary": stats["skipped_binary"],
        "excluded_credentials": stats["excluded_credentials"],
        "excluded_oneshot_watch_count": len(
            stats["excluded_oneshot_watches"]),
        "new_credential_files": sorted(
            set(stats["excluded_credentials"]) - prev_excluded),
        "prev_status": prev_status,
        "generalized_freshness": stats["generalized_freshness"],
        "transport": "host",
        "pushed_sha": prev_pushed_sha,
    }

    if blocked:
        summary["status"] = "gate_blocked"
        summary["gate_hits"] = stats["gate_hits"][:50]
        code = 2
    elif mode == "collect":
        summary["status"] = "collected"
        code = 0
    elif mode == "stage":



        sha, head, detail = commit_changes(REPO, prev_pushed_sha)
        info = pending_info(REPO, prev_pushed_sha)
        write_pending_digest(info, stats["sanitized_files"])
        build_diff_json(REPO, info, stats["sanitized_files"])
        summary["status"] = "staged" if info["commits"] else "nochange"
        summary["commit"] = sha
        summary["head"] = head
        summary["pending_commits"] = info["commits"]
        summary["pending_shortstat"] = info["shortstat"]
        summary["stage_detail"] = detail
        code = 0
    else:
        status, sha, pushed_sha, detail = commit_and_push(
            REPO, prev_pushed_sha)
        summary["status"] = status
        summary["commit"] = sha
        summary["pushed_sha"] = pushed_sha
        summary["push_detail"] = detail
        code = 0 if status in {"ok", "nochange"} else 3

    summary["status_changed"] = summary["status"] != prev_status
    _carry_approval(prev, summary)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
