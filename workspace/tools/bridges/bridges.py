#!/usr/bin/env python3
"""Delegation client CLI (published copy).

Sends delegation requests to the host-side bridge over the
tailnet-only endpoint. Authentication uses a credential surrogate;
without the credential helper this module still imports, but
sending fails closed (see call()). Only the delegation (t3)
commands are included in the published copy.

Usage:
  bridges.py t3 create --project <id> --title <t> --instance <i>
                          --model <m> --file <brief> --task <kind>
                          [--effort <level>]
                          [--work-key <repo#PR|issue#N>]
                          [--no-wait] [--origin <chat_id>]
                          [--watch-label <label>]
                          [--skip-t3check]
                          (Integrated t3check (2000-01-01): before
                           sending, the brief inspection (t3check.py
                           brief --for-model <model>) runs internally
                           and a failure stops the create with nothing
                           sent; after a successful create, the sent
                           verbatim check and the lengths cap check
                           run against the new thread and are embedded
                           in the output JSON under "t3check".
                           Consult-mode creates are exempt (host-side
                           gates). --skip-t3check opts out explicitly
                           and is journaled.
                           After a successful create this also registers
                           the thread in the watch ledger (idempotent,
                           keyed by client_request_id). No waiter is
                           started: the Fast Path waiter is launched by
                           the dispatching chat itself (plan B,
                           2000-01-01). --no-wait is accepted for
                           compatibility and changes nothing.
                           Failures there are warnings on stderr; the
                           create itself is never rolled back or failed.
                           --task selects the reasoning effort from the
                           task mapping in bridges.py: design /
                           final-check / judgement / opinion /
                           implementation -> high, merge / read-only ->
                           medium. Pass --task, not a hand-picked
                           --effort; an explicit --effort that disagrees
                           with the task mapping is an error (xhigh stays
                           explicit-only, <light-model>/<strong-model>-only, for
                           exceptionally heavy judgement). One of
                           --task / --effort is
                           required. The per-instance option ids are
                           filled in and the stored selection is verified
                           after create)
  bridges.py t3 effort <thread_id> --instance <i> --model <m>
                          --set <level>
                          (set + verify the reasoning effort of an
                           existing thread; fails loudly on mismatch)
  bridges.py t3 collect <thread_id> [--ordinal N] [--ack] [--full]
                          (one-command recovery, 2000-01-01: fetch
                           messages once, save the full final report
                           to ~/hooks/state/report-<tid>-<ordinal>.md,
                           run the lengths cap check, and print only
                           a <=3KB excerpt (HUMAN_DIRECT / yoten /
                           conclusion section first) + report_chars /
                           truncated / path as compact JSON. --ack
                           also acks in the same turn (refused when
                           the report is missing or truncation is
                           suspected); without it, ack_cmd is printed
                           ready to run. --full prints the whole
                           report instead of the excerpt: explicit
                           original-text reading for judgement-grade
                           reports only. This replaces the old
                           messages + lengths + ack three-turn
                           recovery on a high-context chat)
  bridges.py t3 messages <thread_id> [--after <ISO8601>] [--limit N]
                          [--summary]
                          (T3 thread messages newer than the watermark,
                           read-only; without --after, the latest N.
                           --summary (Stage 2, 2000-01-01): save the
                           full JSON to ~/hooks/state/messages-<tid>.json
                           and print only a <=3KB summary: excerpt of
                           the last assistant message (yoten/conclusion
                           first) + total_chars / truncated / full_path.
                           Default stays verbatim for internal callers
                           that parse the messages)
  bridges.py t3 runs <thread_id>
                          (T3 thread's latest run status, read-only)
  bridges.py t3 runs-batch <thread_id> [<thread_id> ...]
                          (latest run status for many threads in one
                           bridge call, read-only; thread ids must be
                           UUIDs — one non-UUID id makes the bridge
                           reject the whole batch; max 50 ids per call)
  bridges.py t3 poll <thread_id>:<known_ordinal> [...]
                          [--wait N] [--last-report]
                          (long-poll the bridge until one of the
                           threads' latest run changes or N seconds
                           pass (default 50, bridge clamps to 0-120);
                           a terminal run is always reported as
                           changed, even when known_ordinal already
                           matches it. --last-report attaches the
                           final report of threads that reached a
                           terminal state. Read-only. Terminal rows
                           in poll / runs / runs-batch / final-report
                           carry a "stopvalve" object (exit_reason,
                           trigger_metric, handoff, ...) when the
                           stop valve stopped the run, so a hard
                           kill does not surface as a bare
                           Provider error 143)
  bridges.py t3 final-report <thread_id> [--ordinal N]
                          (final assistant message of the latest
                           run, or run N; read-only)
  bridges.py t3 stopvalve <thread_id>
                          (stop-valve summary incl. 15-line handoff)
  bridges.py t3 stopvalve-records [--limit N]
                          (finished-run stop-valve records)
  bridges.py t3 dispatch <thread_id> --file <message-file>
                          --kind <continuation|correction-ci|correction-review>
                          [--work-key <repo#PR|issue#N>]
                          [--allow-failed-continuation]
                          [--no-wait] [--origin <chat_id>]
                          [--watch-label <label>]
                          [--skip-t3check]
                          (Integrated t3check (2000-01-01): the brief
                           inspection runs report-only (a dispatch file
                           is not necessarily a full brief), except two
                           lightweight hard blocks (Stage 2, 2000-01-01):
                           a VM-local path in the text, or >100K chars
                           (the split threshold) stop the send before
                           anything is journaled; the destination model
                           is read from the dispatch journal's create
                           record and named in the block output.
                           --skip-t3check bypasses both, journaled.
                           After a successful dispatch the
                           sent verbatim check and the lengths cap
                           check run automatically; all results are
                           embedded in the output JSON under "t3check".
                           --skip-t3check opts out explicitly and is
                           journaled.
                           A successful dispatch registers the thread
                           the same way as create (idempotent, keyed by
                           thread and the new run's ordinal). No waiter
                           is started (plan B, 2000-01-01).
                           Send one message to an existing T3 thread
                           via the bridge's guarded dispatch endpoint;
                           no SSH needed. --kind is REQUIRED:
                           continuation = next step of staged work,
                           correction-ci = bounced by a CI failure,
                           correction-review = bounced by the window
                           or a reviewer. A correction-* dispatch is
                           counted against its work chain (--work-key,
                           else the thread itself) and a warning is
                           printed when the model-escalation threshold
                           for the chain is reached.
                           A dispatch onto a thread whose latest run
                           failed / was interrupted / was stopped by
                           the stop valve is blocked by default
                           (sent=false, code=failed_continuation_blocked):
                           restart in a new thread with the 15-line
                           FAILURE_HANDOFF instead. Pass
                           --allow-failed-continuation only when the
                           context itself is the asset)
  bridges.py t3 settle-check <thread_id> [<thread_id> ...]
                          (batch pre-settle check via the bridge's
                           /threads/settle-check endpoint: for each id,
                           whether the thread exists / is already
                           settled, its latest run status and ordinal,
                           and the safety-guard flags (pinned,
                           auto-settle disabled, unfinished subagents,
                           pending background work, unresolved requests,
                           open PR). Read-only; max 50 ids per call)
  bridges.py t3 settle <thread_id>
                          (mark a finished T3 thread settled via the
                           bridge's settle endpoint; no SSH needed)
  bridges.py t3 queued-stale [--min-age-sec N]
                          (list queued runs stuck with no running run
                           ahead of them; default threshold 900s)
  bridges.py t3 queued-cancel <thread_id> <run_id>
  bridges.py t3 queued-promote <thread_id> <queued_run_id> <target_run_id>
                          (clean up a stuck queued run: cancel it, or
                           promote it to steer the target run)
  bridges.py t3 <op> <thread_id> [args]
                          (thread operations via the bridge's generic
                           command endpoint: archive, unarchive,
                           unsettle, snooze --until <ISO>, unsnooze,
                           pin, unpin, mark-unread, visit, stop,
                           auto-settle --on/--off, rename --title <t>,
                           metadata --file <json>, runtime-mode
                           --mode <m>, interaction-mode --mode <m>,
                           model/switch --instance <i> --model <m>,
                           fork --source-point <json>,
                           dismiss-input --request <id>,
                           accept-delivery --message <id>,
                           reorder --order-key <k> [--active],
                           cmd --file <json> for a raw command;
                           deletions are not supported)
  bridges.py t3 project-create --project <id> --title <t> --root <path>
  bridges.py t3 project-update --project <id> --file <json>
                          (project ids may be bare uuids or mcp:<uuid>
                           for MCP-registered projects)
"""
import hashlib, json, os, re, shlex, subprocess, sys, urllib.request, urllib.parse, uuid

sys.path.insert(0, os.environ.get("DYNAMIC_CREDENTIALS_BIN", "<connector-setup-bin>"))
try:
    from dynamic_credentials import (
        add_surrogate_to_request, DynamicCredentialError)
    _CRED_UNAVAILABLE = None
except Exception as _cred_exc:
    # Published copy: import stays possible without the
    # credential helper; sending fails closed in call()
    # unless BRIDGES_ALLOW_UNAUTH=1 is set explicitly for
    # local pre-token testing.
    add_surrogate_to_request = None
    _CRED_UNAVAILABLE = type(_cred_exc).__name__

_warned_unauth = set()


def _warn_unauth(kind):
    """Warn once per bridge kind when a request goes out unauthenticated
    because the credential surrogate could not be attached."""
    if kind not in _warned_unauth:
        _warned_unauth.add(kind)
        print(f"WARNING: no credential surrogate for bridge '{kind}'; "
              f"sending request WITHOUT authentication (credential not "
              f"registered yet, or helper unavailable)", file=sys.stderr)

# Host is environment-specific: override with BRIDGES_HOST when
# reusing this client against a different bridge host.
HOST = os.environ.get("BRIDGES_HOST", "<tailnet-host>")
PORTS = {"t3": 10014, }
# One entry port with /<bridge>/... path routing is the
# default; BRIDGES_FRONT_GATE=0 rolls back to the legacy
# per-bridge ports in PORTS.
FRONT_GATE_PORT = 10044
def bridge_url(kind, path):
    if os.environ.get("BRIDGES_FRONT_GATE") != "0":
        return f"https://{HOST}:{FRONT_GATE_PORT}/{kind}{path}"
    return f"https://{HOST}:{PORTS[kind]}{path}"
CREDS = {"t3": "custom.host-t3",
         }

# --- Dispatch journal (write-ahead) -------------------------------------
# T3 thread creation is not idempotent, and a Muse service restart can lose
# a create/dispatch result. bridges.py therefore records the intent BEFORE
# sending and the outcome right after, inside the same process, so the
# journal can never be skipped by the caller. Pending intents (an intent
# with no closing record) are listed by dispatch_journal.py pending and by
# the pipeline-watch-sweep hook. Journal failures must never break the
# actual operation, so every write is best-effort.
import datetime as _dt
_JOURNAL_PATH = os.path.expanduser("~/hooks/state/dispatch-journal.jsonl")

def _journal(rec):
    try:
        jst = _dt.timezone(_dt.timedelta(hours=9))
        rec = {"at": _dt.datetime.now(jst).strftime("%Y-%m-%d %H:%M:%S JST"),
               **rec}
        os.makedirs(os.path.dirname(_JOURNAL_PATH), exist_ok=True)
        with open(_JOURNAL_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except Exception as e:  # never break the real operation
        print(f"warning: dispatch journal write failed: {e}",
              file=sys.stderr)

# --- Dispatch kinds and correction counting (2000-01-01, round-2 A1) ---
# --kind is REQUIRED on t3 dispatch (same pattern as --task on create).
# The old undifferentiated "correction" is split by who bounced the
# work, because the escalation thresholds differ:
#   continuation      next step of staged work (not a bounce)
#   correction-ci     bounced by a CI failure
#   correction-review bounced by the window / a reviewer
# "unspecified" is no longer written for new records. Historical kinds
# ("new", "correction", "unspecified") stay readable; the counting
# mapping is defined once in dispatch_journal.py and mirrored here:
# a legacy "correction" counts toward the correction-ci bucket, which
# reproduces the pre-split rule "warn at 2 corrections".
DISPATCH_KINDS = ("continuation", "correction-ci", "correction-review")

# Escalation thresholds: one review bounce already means the first
# model misread the work, so it escalates at 1; CI bounces can be
# flaky or environmental, so they escalate at 2.
ESCALATE_REVIEW_AT = 1
ESCALATE_CI_AT = 2

# Model-name normalization (round-2 A1): the journal historically
# mixes "<light-model>" (14 records) with "<provider-a>-<light-model>" (77). Normalize
# the one known alias at validation time; every other name passes
# through untouched.
MODEL_ALIASES = {"<light-model>": "<provider-a>-<light-model>"}
MODEL_ALIAS_INSTANCES = {"<light-model>": "<provider-a>Agent"}

# Role aliases come from the single canon file tools/role-config.json,
# so switching to a new model release is a one-line change there. A
# missing or unreadable file keeps the built-in alias only (fail-open,
# the same policy as the circuit gate).
def _load_role_config():
    here = os.path.dirname(os.path.abspath(__file__))
    # Production keeps role-config.json one level above tools/bin/,
    # while standalone/staging copies place them side by side.
    candidates = (os.path.join(here, "..", "role-config.json"),
                  os.path.join(here, "role-config.json"))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        roles = data.get("roles", {})
        aliases = {}
        instances = {}
        for role, spec in roles.items():
            if isinstance(spec, dict) and spec.get("model"):
                aliases[role] = spec["model"]
                if spec.get("instance"):
                    instances[role] = spec["instance"]
        for family, role in (data.get("family_role") or {}).items():
            spec = roles.get(role) or {}
            if spec.get("model"):
                aliases.setdefault(family, spec["model"])
                if spec.get("instance"):
                    instances.setdefault(family, spec["instance"])
        return aliases, instances
    return {}, {}

def _load_role_aliases():
    return _load_role_config()[0]

_loaded_aliases, _loaded_instances = _load_role_config()
MODEL_ALIASES.update(_loaded_aliases)
MODEL_ALIAS_INSTANCES.update(_loaded_instances)

def _normalize_model(model):
    """Return (model, note): note is "given -> canonical" when an
    alias was normalized, else None."""
    if model in MODEL_ALIASES:
        return MODEL_ALIASES[model], f"{model} -> {MODEL_ALIASES[model]}"
    return model, None

def _guard_model_instance(raw_model, model, model_note, instance_id):
    # Explicit full model IDs are a first-class path so cross-provider
    # combinations (e.g. <provider-a>-<mid-model> on instance_b) are respected;
    # only aliases are bound to their home instance to prevent silent
    # provider mismatches.
    if not model_note:
        return
    want_inst = MODEL_ALIAS_INSTANCES.get(raw_model)
    if not want_inst:
        # Prefix fallback keeps the guard active if role-config.json is
        # unreadable or omits an instance field.
        want_inst = ("<provider-a>Agent" if model.startswith("<provider-a>-")
                     else "<instance-b>" if model.startswith("<provider-b>-")
                     else None)
    if want_inst and instance_id != want_inst:
        raise SystemExit(
            f"model {raw_model} resolves to {model} ({want_inst}), "
            f"not {instance_id}; pass the full model ID ({model}) "
            f"explicitly to use it with {instance_id}")

def _count_corrections(work_key=None, thread_id=None):
    """Count correction dispatches in the journal for one work chain.

    The chain is identified by work_key when given, else by thread_id.
    Legacy "correction" records count toward the CI bucket (see the
    mapping note above). Never raises: counting must not break the
    dispatch it rides on.
    """
    counts = {"correction-review": 0, "correction-ci": 0,
              "correction-legacy": 0}
    try:
        with open(_JOURNAL_PATH, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except Exception:
        lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("kind") != "intent" or rec.get("op") != "dispatch":
            continue
        if work_key is not None:
            if rec.get("work_key") != work_key:
                continue
        elif rec.get("thread_id") != thread_id:
            continue
        dk = rec.get("dispatch_kind")
        if dk in counts:
            counts[dk] += 1
        elif dk == "correction":
            counts["correction-legacy"] += 1
    eff_ci = counts["correction-ci"] + counts["correction-legacy"]
    return {
        "chain": work_key if work_key is not None else thread_id,
        "work_key": work_key,
        "thread_id": thread_id,
        "correction_review": counts["correction-review"],
        "correction_ci": counts["correction-ci"],
        "correction_legacy": counts["correction-legacy"],
        "correction_ci_effective": eff_ci,
        "corrections_total": counts["correction-review"] + eff_ci,
        "escalation_recommended": (
            counts["correction-review"] >= ESCALATE_REVIEW_AT
            or eff_ci >= ESCALATE_CI_AT),
    }

# --- Continuation TTL warning (2000-01-01, round-6 finding) ---------
# <provider-a>'s prompt cache lives about 5 minutes. Continuing a thread
# after the TTL lapses re-creates the whole history as cache_creation:
# measured in the round-6 audit, the 81 runs continued after a >5 min
# gap burned 31.6% of all cache_creation (5.1x the within-TTL rate).
# This stays advisory on purpose: the window sometimes has a real
# reason to continue an old thread, so bridges.py only warns on
# stderr and never blocks the dispatch. Any failure to learn the
# completion time (bridge error, non-terminal latest run, missing
# timestamp) silently skips the warning -- a nicety must not break
# or delay the operation it rides on.
_TTL_WARN_SECS = 5 * 60
_TERMINAL_RUN_STATUSES = ("completed", "failed", "cancelled", "canceled", "interrupted", "rolled_back")

def _warn_if_stale_continuation(tid):
    """Print a stderr WARN when thread tid's latest run finished
    more than 5 minutes ago. Never raises."""
    try:
        out = call("t3", f"/thread/{tid}/runs", timeout=30)
        latest = (out or {}).get("latest") or {}
        if latest.get("status") not in _TERMINAL_RUN_STATUSES:
            return
        raw = latest.get("completed_at")
        if not raw:
            return
        done = _dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if done.tzinfo is None:
            done = done.replace(tzinfo=_dt.timezone.utc)
        age = (_dt.datetime.now(_dt.timezone.utc) - done).total_seconds()
        if age > _TTL_WARN_SECS:
            print(
                "WARN: 前回 run の完了から "
                f"{int(age // 60)} 分経過している。5分キャッシュ TTL を"
                "跨いだ継続は履歴全体が cache_creation として再作成され"
                "大きく焼ける。5分以内の継続か、新規スレッド＋蒸留した"
                "引き継ぎへの切り替えを検討すること",
                file=sys.stderr)
    except Exception:
        return

# --- Continuation context-size warning (2000-01-01) -------------------
# input_tokens stops (4 post-demotion) came from long continuation
# threads whose context had piled up. The mechanical judgment point is
# the run ordinal at dispatch: from the 5th run on, warn and recommend
# switching to a new thread with a distilled handoff unless the asset
# really lives in this thread. Advisory only, like the TTL warning:
# continuation is sometimes the right call, so never block.
_CONTINUATION_WARN_ORDINAL = 4

def _continuation_context_warning(pre_ordinal):
    """Warning text when dispatching onto a thread that already has
    >= _CONTINUATION_WARN_ORDINAL finished runs, else None."""
    if not isinstance(pre_ordinal, int) \
            or pre_ordinal < _CONTINUATION_WARN_ORDINAL:
        return None
    return (
        f"WARN: このスレッドは既に{pre_ordinal} run 終わっている。"
        "継続便は文脈が積み上がり input_tokens 天井に当たりやすい"
        "（降格後4件）。資産がこのスレッド内にある場合を除き、"
        "新規スレッド＋蒸留した引き継ぎ（要約）への切り替えを"
        "検討すること")

# --- Failed-run continuation block (2000-01-01) -----------------------
# A continuation dispatch onto a thread whose latest run failed, was
# interrupted, or was stopped by the stop valve is blocked by default:
# measured on thread 9679c658, failed runs were continued ord3..11 and
# each continuation re-burned the piled-up context instead of restarting
# clean. The canon (BRIEF-PROCEDURES section 11) already said to restart
# in a new thread with the 15-line FAILURE_HANDOFF; this makes the
# default mechanical. --allow-failed-continuation is the explicit
# override for the rare case where the context itself is the asset.
# Steering into a still-running run is never blocked.
_FAILED_CONTINUATION_STATUSES = ("failed", "interrupted")

def _failed_continuation_block(latest, stopvalve):
    """Block payload when dispatching onto latest would continue a
    failed/stopped run, else None. Pure: latest is the runs latest row,
    stopvalve the terminal summary attached to the runs response."""
    if not isinstance(latest, dict) or not latest:
        return None
    status = latest.get("status")
    if status not in _TERMINAL_RUN_STATUSES:
        return None
    sv = stopvalve if isinstance(stopvalve, dict) else {}
    exit_reason = sv.get("exit_reason")
    stopped = bool(sv.get("trigger_metric") or sv.get("hard")) or (
        exit_reason is not None and exit_reason != "completed")
    if status not in _FAILED_CONTINUATION_STATUSES and not stopped:
        return None
    return {
        "ok": False,
        "sent": False,
        "code": "failed_continuation_blocked",
        "latest_status": status,
        "latest_ordinal": latest.get("ordinal"),
        "stopvalve": sv or None,
        "fix_hint": (
            "直前 run が失敗・停止しているため継続 dispatch を既定で"
            "ブロックした。新規スレッド＋15行 FAILURE_HANDOFF（終端"
            "回収の stopvalve.handoff）で再起動すること。文脈自体が"
            "資産で継続が本当に必要な場合だけ "
            "--allow-failed-continuation を付けて再送する。"),
    }

# --- Fast Path auto-register (2000-01-01) ------------------------------
# A manual "register, then start watch_wait" pair after every dispatch was
# skipped often enough to leave no_waiter records. A successful create /
# dispatch now registers itself. Everything here is best-effort: the
# dispatch has already happened, and failing the CLI would only invite a
# retry that dispatches twice, so problems are warnings on stderr.
#
# Only the register is automated (plan B, decided 2000-01-01). A detached
# waiter was considered and dropped: the Fast Path hand-off travels
# through the origin chat's own foreground watch_wait stdout, so a
# detached waiter's output has no reader. The foreground waiter stays a
# manual step for the dispatching chat (BRIEF-PROCEDURES §9); with the
# ledger entry guaranteed, the second layer (watch_ack.py due) can always
# recover a delivery whose waiter was never started.
_WATCH_DIR = os.path.dirname(os.path.abspath(__file__))
_WATCH_STATE_DIR = os.path.expanduser("~/hooks/state")

def _response_ok(out):
    """A dispatch/create response counts as successful when it is a dict
    that does not say otherwise (ok is False / error present)."""
    return (isinstance(out, dict) and out.get("ok") is not False
            and not out.get("error"))

def _opt_value(rest, name):
    if name not in rest:
        return None
    i = rest.index(name)
    if i + 1 >= len(rest):
        raise SystemExit(f"{name} requires a value")
    return rest[i + 1]

def _watch_warn(msg):
    print(f"warning: fastpath auto-watch: {msg}", file=sys.stderr)

def _ledger_label(tid):
    """The label already in the watch ledger, so a later dispatch does not
    overwrite a meaningful label with a generic one."""
    try:
        with open(os.path.join(_WATCH_STATE_DIR, "watch-ledger.json"),
                  encoding="utf-8") as fh:
            for e in json.load(fh).get("entries", []):
                if e.get("thread_id") == tid and e.get("label"):
                    return e["label"]
    except Exception:
        pass
    return None

def _watch_register(tid, label, run_key, origin, delivery_mode=None):
    cmd = [sys.executable, os.path.join(_WATCH_DIR, "watch_ack.py"),
           "register", tid, label, "--run-key", run_key]
    if origin:
        cmd += ["--origin", origin]
    if delivery_mode:
        cmd += ["--delivery-mode", delivery_mode]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception as e:
        _watch_warn(f"register failed to run: {e!s:.200}")
        return False
    if r.returncode != 0:
        _watch_warn(f"register exited {r.returncode}: "
                    f"{(r.stderr or '').strip()[:200]}")
        return False
    return True

_DELIVERY_MODES = ("user_waiting", "pipeline_internal", "milestone_only")
_ANCHOR_BRIEF = "/tmp/anchor-brief.txt"

def _delivery_mode_of(rest, brief_path):
    """Delivery mode for the watch registration. An explicit
    --delivery-mode wins. The anchor brief defaults to
    pipeline_internal: its answer is plumbing, and the user ruled on
    2000-01-01 that anchor answers are not reported. The anchor prompt
    itself stays untouched; the brief path is its stable marker (the
    prompt already uses it for the double-dispatch check)."""
    mode = _opt_value(rest, "--delivery-mode")
    if mode is not None:
        if mode not in _DELIVERY_MODES:
            raise SystemExit(
                f"--delivery-mode must be one of {_DELIVERY_MODES}")
        return mode
    if brief_path == _ANCHOR_BRIEF:
        return "pipeline_internal"
    return None

_SESSION_MODES = ("worker", "consult", "bare")

def _session_mode_of(rest, brief_path):
    """Session mode for a create. An explicit --session-mode wins.
    The anchor brief defaults to bare: the anchor is a
    minimal plumbing run and must not carry the AGENTS-worker
    scaffold in its context (user ruling, 2000-01-01). Everything
    else stays worker, so other runs are unaffected."""
    mode = _opt_value(rest, "--session-mode")
    if mode is not None:
        if mode not in _SESSION_MODES:
            raise SystemExit(
                f"--session-mode must be one of {_SESSION_MODES}")
        return mode
    if brief_path == _ANCHOR_BRIEF:
        return "bare"
    return "worker"

# Delivery modes whose result is not handed to a chat through a foreground
# waiter: the second layer (watch_ack.py due) is their intended receiver, so
# demanding a waiter would only create noise.
_NO_WAITER_MODES = ("pipeline_internal", "milestone_only")
_WAIT_MAX_SECS = 3600
_WAIT_GRACE_SECS = 90

def _fastpath_handoff(tid, label, after_ordinal, origin, delivery_mode,
                      registered):
    """What the dispatching chat must still do, as data the chat cannot
    skim past: a ready-to-run waiter command (or the reason there is none)
    and warnings. Starting the waiter stays the chat's job (plan B): a
    waiter started here would write to a stdout nobody reads.

    A missing origin or an unknown after-ordinal withholds the command
    instead of guessing: a guessed origin sends re-delivery to the wrong
    chat, and after-ordinal 0 on a thread with finished runs would hand
    off a stale report immediately."""
    required = delivery_mode not in _NO_WAITER_MODES
    warnings = []
    if not registered:
        warnings.append(
            "register failed: the second layer cannot recover this thread "
            "from the ledger; start the waiter AND run `watch_ack.py "
            f"register {tid} <label>` by hand")
    origin = origin or None
    fp = {"required": required, "registered": bool(registered),
          "origin": origin, "origin_missing": origin is None,
          "after_ordinal": after_ordinal, "waiter_cmd": None,
          "verify_cmd": None, "warnings": warnings}
    if not required:
        fp["note"] = (f"delivery_mode={delivery_mode}: no foreground waiter "
                      "needed; the second layer receives this thread")
        return fp
    wait_py = os.path.join(_WATCH_DIR, "watch_wait.py")
    base = ["python3", wait_py, "--thread", tid]
    tail = ["--max-wait", str(_WAIT_MAX_SECS),
            "--grace", str(_WAIT_GRACE_SECS)]
    fp["verify_cmd"] = shlex.join(base + ["--check-lease"])
    if origin is None:
        warnings.append(
            "origin missing: the ledger origin defaulted to 'main', so a "
            "lost hand-off is re-delivered to main, not to this chat. "
            "watch_wait.py refuses to start without --origin; pass this "
            "chat's id (or 'main' if this IS the main chat) and pass "
            "--origin to bridges.py on the next create/dispatch")
        fp["waiter_cmd_template"] = " ".join([
            shlex.join(base), "--after-ordinal",
            "<N>" if after_ordinal is None else str(after_ordinal),
            "--label", shlex.quote(label), "--origin <chat_id>",
            shlex.join(tail)])
    elif after_ordinal is None:
        warnings.append(
            "after-ordinal unknown (the pre-dispatch run list could not be "
            "read): read it with `bridges.py t3 runs <tid>` and pass the "
            "latest ordinal; a guessed value can hand off an old report")
    else:
        fp["waiter_cmd"] = shlex.join(
            base + ["--after-ordinal", str(after_ordinal),
                    "--label", label, "--origin", origin] + tail)
    fp["action"] = (
        "START THE WAITER NOW in a background exec (waiter_cmd), then "
        "run verify_cmd; if you do not, say so in this chat"
        if fp["waiter_cmd"] else
        "waiter_cmd is withheld (see warnings); resolve them, then start "
        "the waiter in a background exec, or say in this chat that you "
        "did not")
    return fp

def _log_fastpath_issued(tid, fp, label=None):
    """One line per issued hand-off. It lets fastpath_stats tell a
    no_waiter thread whose chat held the command from one that never had
    it, which decides whether the next fix is a stronger nudge or origin
    hygiene. Best effort: stats input, never a reason to fail a dispatch."""
    try:
        os.makedirs(_WATCH_STATE_DIR, exist_ok=True)
        rec = {"ts": _dt.datetime.now(_dt.timezone.utc).isoformat(),
               "thread_id": tid, "required": fp["required"],
               "origin": fp["origin"], "origin_missing": fp["origin_missing"],
               "waiter_cmd_issued": bool(fp["waiter_cmd"]),
               # 催促（watch_ack.py waiter_nudges）が派遣元へそのまま
               # 渡せるよう、完成コマンドと材料も残す（2000-01-01）。
               "waiter_cmd": fp["waiter_cmd"],
               "verify_cmd": fp.get("verify_cmd"),
               "after_ordinal": fp.get("after_ordinal"),
               "label": label}
        with open(os.path.join(_WATCH_STATE_DIR, "fastpath-issued.jsonl"),
                  "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass

def _auto_watch(tid, label, run_key, after_ordinal, origin=None,
                no_wait=False, deduped=False, delivery_mode=None):
    """Register the thread (idempotent by run_key) and return the fastpath
    hand-off dict for the caller to put in its output. Never raises; None
    only when even building the hand-off failed.

    Registration only (plan B): bridges.py never starts a waiter, because
    a detached waiter's stdout reaches no chat. no_wait and deduped are
    kept so call sites can state their context; they no longer change the
    behavior."""
    registered = False
    try:
        registered = _watch_register(tid, label, run_key, origin,
                                     delivery_mode)
        if registered:
            print(f"fastpath: registered {tid}", file=sys.stderr)
    except Exception as e:
        _watch_warn(f"unexpected error: {e!s:.200}")
    try:
        fp = _fastpath_handoff(tid, label, after_ordinal, origin,
                               delivery_mode, registered)
        for w in fp["warnings"]:
            print(f"WARN: fastpath: {w}", file=sys.stderr)
        if fp["waiter_cmd"]:
            print("FASTPATH ACTION REQUIRED: start this in a background "
                  f"exec now, then verify:\n  {fp['waiter_cmd']}\n  "
                  f"{fp['verify_cmd']}", file=sys.stderr)
        _log_fastpath_issued(tid, fp, label)
        return fp
    except Exception as e:
        _watch_warn(f"hand-off notice failed: {e!s:.200}")
        return None


def _circuit_gate(provider, priority, force):
    # Usage-based dispatch gating is not part of the published copy.
    return None
def _priority_of(rest):
    if "--priority" in rest:
        p = rest[rest.index("--priority") + 1]
        if p not in ("high", "mid", "low"):
            raise SystemExit(
                f"--priority must be high|mid|low, got {p!r}")
        return p
    return "mid"

# --- Budget profile declaration (2000-01-01, run-metrics decision) ---
# The brief declares one of a fixed set of budget presets instead of a
# free-form number (free numbers inflate and undeclared runs used to be
# uncapped). The declaration is recorded in the dispatch journal so
# a run-metrics collector can attach it to per-run records; enforcement
# lives in the the dispatch gate, not here. Absent flag means
# "not declared on this call": create records the default "S",
# dispatch records None (inherit the thread's declared profile).
BUDGET_PROFILES = ("<light-model>-recon", "S", "M", "L", "XL")
# 3-band entry names (2000-01-01 consult): the operator-facing profile
# is a role, not a size guess -- recon (read-only survey),
# exec-standard (the default edit band), exec-heavy (checkpointed).
# They are aliases only at this entrance: the declaration injected
# into the brief body and the journal record use the canonical name
# the stop valve already knows, so valve limits stay untouched.
# Legacy S/M/L/XL/<light-model>-recon remain accepted for compatibility.
BUDGET_PROFILE_ALIASES = {"recon": "<light-model>-recon",
                          "exec-standard": "L",
                          "exec-heavy": "XL",
                          # Audit/full-read runs hit the recon ceiling
                          # (2000-01-01: audit run hard-killed twice at
                          # the recon cap) because the work type and the
                          # limit were mismatched. Declaring the work
                          # type explicitly maps to XL limits; the XL
                          # budget_reason requirement still applies.
                          "audit": "XL"}
BUDGET_PROFILE_NAMES = tuple(BUDGET_PROFILE_ALIASES) + BUDGET_PROFILES

def _canonical_budget_profile(p):
    """Map a 3-band alias to its canonical profile; pass canonical
    (and unknown) values through unchanged."""
    return BUDGET_PROFILE_ALIASES.get(p, p)

def _budget_profile_of(rest):
    if "--budget-profile" not in rest:
        return None
    i = rest.index("--budget-profile")
    if i + 1 >= len(rest):
        raise SystemExit("--budget-profile requires a value: "
                         + "|".join(BUDGET_PROFILE_NAMES))
    p = rest[i + 1]
    if p not in BUDGET_PROFILE_NAMES:
        raise SystemExit(
            f"--budget-profile must be one of "
            f"{'|'.join(BUDGET_PROFILE_NAMES)}, got {p!r}")
    return _canonical_budget_profile(p)

# The valve reads the profile from the brief body, so a profile given
# only as a CLI flag never reaches it. Injecting at send time keeps the
# flag and the body from silently disagreeing, without touching the
# operator's brief file.
_BUDGET_DECL_RE = re.compile(r"^\s*budget_profile\s*:\s*(.*?)\s*$")
_BUDGET_REASON_RE = re.compile(r"^\s*budget_reason\s*:\s*(.*?)\s*$")
_FM_LINE_RE = re.compile(r"^\s*$|^\s*#|^[A-Za-z_][\w-]*\s*:")

def _unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v

def _reason_line(reason):
    # A plain scalar breaks on ": " or " #" in YAML-style frontmatter.
    if (": " in reason or " #" in reason
            or reason[0] in "[{&*!|>'\"%@`"):
        return "budget_reason: " + json.dumps(reason, ensure_ascii=False)
    return "budget_reason: " + reason

def _check_body_xl_reason(text):
    # Without the CLI flag the body goes out untouched, and the host then
    # silently falls back to S for XL without a reason. Mirror the host
    # reading (first declaration above the first "## " wins) so that path
    # fails before sending, like the flag path does.
    first_profile = first_reason = None
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        line = line.rstrip("\r")
        m = _BUDGET_DECL_RE.match(line)
        if m and first_profile is None:
            first_profile = m.group(1).strip().strip("`'\"").strip()
        m = _BUDGET_REASON_RE.match(line)
        if m and first_reason is None:
            first_reason = m.group(1).strip().strip("`'\"").strip()
    if _canonical_budget_profile(first_profile) == "XL" \
            and not first_reason:
        raise ValueError("budget profile XL (exec-heavy) needs a "
                         "reason: pass --budget-reason or put "
                         "budget_reason in the brief")

def _rewrite_budget_decl_line(line, profile):
    cr = "\r" if line.endswith("\r") else ""
    core = line[:-1] if cr else line
    return re.sub(r"^(\s*budget_profile\s*:\s*).*?$",
                  lambda m: m.group(1) + profile, core) + cr

def _normalize_body_budget_declarations(text):
    """Rewrite 3-band declarations above the first "## " to the
    canonical name the valve reads. Canonical/unknown values and
    prose below the first heading are left as they are."""
    lines = text.split("\n")
    end = next((i for i, l in enumerate(lines) if l.startswith("## ")),
               len(lines))
    changed = False
    for i in range(end):
        m = _BUDGET_DECL_RE.match(lines[i].rstrip("\r"))
        if m:
            raw = m.group(1).strip().strip("`'\"").strip()
            canon = _canonical_budget_profile(raw)
            if canon != raw:
                lines[i] = _rewrite_budget_decl_line(lines[i], canon)
                changed = True
    return "\n".join(lines) if changed else text


def _inject_budget_declaration(text, profile, reason):
    """Return the brief body with budget_profile (and budget_reason)
    declared. Raises ValueError when the body contradicts the flags or
    an XL profile has no reason. profile None: body returned as is,
    except a 3-band body declaration is rewritten to canonical."""
    if profile is None:
        _check_body_xl_reason(text)
        return _normalize_body_budget_declarations(text)
    if profile not in BUDGET_PROFILE_NAMES:
        raise ValueError(f"unknown budget profile {profile!r}")
    profile = _canonical_budget_profile(profile)
    if reason is not None:
        reason = reason.strip()
        if not reason or "\n" in reason or "\r" in reason:
            raise ValueError("--budget-reason must be a non-empty "
                             "single line")
    lines = text.split("\n")
    # Declarations live above the first "## " heading only; later
    # occurrences are prose and must not be read as declarations.
    end = next((i for i, l in enumerate(lines) if l.startswith("## ")),
               len(lines))
    # Frontmatter only when closed and made of key: value / blank /
    # comment lines; otherwise a leading "---" is just a rule.
    fm = False
    if lines and lines[0].rstrip() == "---":
        close = next((j for j in range(1, end)
                      if lines[j].rstrip() == "---"), None)
        if close is not None and all(_FM_LINE_RE.match(l)
                                     for l in lines[1:close]):
            fm = True
    decl_at = None
    reason_at = None
    declared = []
    old_reasons = []
    for i in range(end):
        m = _BUDGET_DECL_RE.match(lines[i].rstrip("\r"))
        if m:
            declared.append(_unquote(m.group(1)))
            if decl_at is None:
                decl_at = i
        m = _BUDGET_REASON_RE.match(lines[i].rstrip("\r"))
        if m and _unquote(m.group(1)):
            old_reasons.append(_unquote(m.group(1)))
            if reason_at is None:
                reason_at = i
    # A body declaration in 3-band terms agrees with the flag when
    # both map to the same canonical profile; only a real mismatch
    # (different canonical profile) contradicts.
    bad = [d for d in declared
           if _canonical_budget_profile(d.strip().strip("`")) != profile]
    if bad:
        raise ValueError(
            f"brief already declares budget_profile: {bad[0]} but "
            f"--budget-profile is {profile}")
    if reason is not None and profile != "XL":
        raise ValueError("--budget-reason applies to --budget-profile "
                         "XL (exec-heavy) only")
    if reason is not None and old_reasons and any(
            r != reason for r in old_reasons):
        raise ValueError("brief already declares a different "
                         "budget_reason than --budget-reason")
    if profile == "XL" and reason is None and not old_reasons:
        raise ValueError("budget profile XL (exec-heavy) needs a "
                         "reason: pass --budget-reason or put "
                         "budget_reason in the brief")
    add_reason = reason is not None and not old_reasons
    if decl_at is not None:
        # Rewrite an agreeing 3-band declaration to the canonical
        # name: left as-is, the valve would not recognise it.
        changed = False
        for i in range(end):
            m = _BUDGET_DECL_RE.match(lines[i].rstrip("\r"))
            if m and _unquote(m.group(1)).strip().strip("`") \
                    in BUDGET_PROFILE_ALIASES:
                lines[i] = _rewrite_budget_decl_line(lines[i], profile)
                changed = True
        if not add_reason:
            return "\n".join(lines) if changed else text
        lines[decl_at + 1:decl_at + 1] = [_reason_line(reason)]
        return "\n".join(lines)
    ins = [f"budget_profile: {profile}"]
    if add_reason:
        ins.append(_reason_line(reason))
    if fm:
        lines[1:1] = ins
    else:
        # Blank line so the bare declaration is not glued to the first
        # paragraph of the brief.
        lines[0:0] = ins + [""]
    return "\n".join(lines)

def _body_budget_profile(text):
    """Canonical budget_profile declared above the first heading."""
    for line in text.split("\n"):
        if line.startswith("## "):
            break
        m = _BUDGET_DECL_RE.match(line.rstrip("\r"))
        if m:
            raw = m.group(1).strip().strip("`'\"").strip()
            return _canonical_budget_profile(raw)
    return None

_WALLCLOCK_DECL_RE = re.compile(r"^\s*wallclock\s*:\s*(.*?)\s*$")

def _inject_wallclock_declaration(text, wallclock):
    """Return brief body with `wallclock: heavy` declared above the
    first heading. Long test/CI waits count toward the valve's
    wallclock limit (L = 1500s): a mid_model run hard-stopped with
    Provider error 143 while sleep-polling a test suite, 3 runs in
    a row (2000-01-01). The valve already honours wallclock: heavy
    (inherited on dispatch); this entrance makes it declarable from
    the CLI like the budget profile. None: body unchanged."""
    if wallclock is None:
        return text
    if wallclock != "heavy":
        raise SystemExit("--wallclock must be heavy")
    lines = text.split("\n")
    end = next((i for i, l in enumerate(lines) if l.startswith("## ")),
               len(lines))
    for i in range(end):
        m = _WALLCLOCK_DECL_RE.match(lines[i].rstrip("\r"))
        if m:
            raw = _unquote(m.group(1)).strip().strip("`")
            if raw != "heavy":
                raise SystemExit(
                    f"brief already declares wallclock: {raw} but "
                    "--wallclock is heavy")
            return text
    fm = False
    if lines and lines[0].rstrip() == "---":
        close = next((j for j in range(1, end)
                      if lines[j].rstrip() == "---"), None)
        if close is not None and all(_FM_LINE_RE.match(l)
                                     for l in lines[1:close]):
            fm = True
    if fm:
        lines[1:1] = ["wallclock: heavy"]
    else:
        lines[0:0] = ["wallclock: heavy", ""]
    return "\n".join(lines)

def _declare_budget_in_text(rest, text, require=False):
    profile = _budget_profile_of(rest)
    reason = _opt_value(rest, "--budget-reason")
    if reason is not None and profile is None:
        raise SystemExit("--budget-reason requires --budget-profile")
    # Undeclared worker creates silently fell back to S (the smallest
    # band): post-demotion mid_model runs stopped 84% when undeclared vs
    # 52% declared, mostly on api_turns/wallclock. The profile choice
    # must be explicit at create; dispatch inherits, consult/bare exempt.
    if require and profile is None and _body_budget_profile(text) is None:
        raise SystemExit(
            "t3 create requires a budget profile: pass "
            "--budget-profile exec-standard (default edit band), "
            "recon, or exec-heavy --budget-reason <why>; undeclared "
            "runs fall back to S and stop mid-task")
    try:
        text = _inject_budget_declaration(text, profile, reason)
    except ValueError as e:
        raise SystemExit(f"budget declaration: {e}")
    return _inject_wallclock_declaration(
        text, _opt_value(rest, "--wallclock"))

# JSONL log; a run-metrics collector attaches the nearest samples to
# each run and marks them as approximations. Best-effort: a failed
# sample write must never affect the dispatch it rides on.

# --- Reasoning effort (task-dependent, decided by the user 2000-01-01) ---
# Mapping: judgement/design/final-confirmation/implementation runs
# use "high"; merge runs and read-only light checks use "medium";
# "xhigh" is <light-model>/<strong-model>-only and explicit-only (light_model: escalation step
# before <mid-model>; strong_model allowed by the user's 2000-01-01 decision so heavy
# judgement on strong_model can ask for more than "high" without going to max).
# "max" is <strong-model>-only and explicit-only
# (user correction 2000-01-01: max can be specified for <strong-model>; the task
# mapping still derives "high", so max is reached only via --effort max
# without --task).
# The option id that actually takes effect differs per instance
# (measured 2000-01-01): <provider-a>Agent's executor reads only "effort"
# while storage accepts "reasoningEffort" too, so BOTH ids are written;
# instance_b ignores "reasoningEffort" and reads "thought_level".
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

# Task kind -> effort. This table is the Jev-style selection table from
# AGENTS.md ("モデルと推論強度の選択") expressed as deterministic code:
# the window passes the task kind, bridges.py decides the effort, so the
# choice no longer depends on the window remembering to pick a level.
# "xhigh" is deliberately not reachable from a task kind: it is reserved
# for exceptionally heavy judgement on <light-model>/<strong-model> and stays explicit-only.
TASK_EFFORT = {
    "design": "high",
    "final-check": "high",
    "final": "high",
    "final-confirmation": "high",
    "judgement": "high",
    "judgment": "high",
    "decision": "high",
    "opinion": "high",
    "consultation": "high",
    "implementation": "high",
    "implement": "high",
    "merge": "medium",
    "execution": "medium",
    "read-only": "medium",
    "readonly": "medium",
    "read": "medium",
    "light-check": "medium",
}

def _effort_for_task(task, explicit_effort=None):
    """Resolve the effort for a create call.

    With --task, the mapping decides and an explicit --effort must agree
    with it. Without --task, an explicit --effort is the (legacy) way in.
    With neither, refuse: silently falling back to the thread default is
    exactly the failure this mechanism exists to prevent.
    """
    if task is not None:
        key = task.strip().lower()
        if key not in TASK_EFFORT:
            raise SystemExit(
                f"error: --task must be one of {sorted(TASK_EFFORT)}, "
                f"got {task!r}")
        derived = TASK_EFFORT[key]
        if explicit_effort is not None and explicit_effort != derived:
            raise SystemExit(
                f"error: --effort {explicit_effort!r} disagrees with "
                f"--task {task!r} (mapping: {derived!r}); drop --effort "
                f"and let the task mapping decide, or fix the task kind")
        return derived
    if explicit_effort is not None:
        return explicit_effort
    raise SystemExit(
        "error: t3 create requires --task <kind> (or an explicit "
        "--effort <level>); refusing to create a thread at the default "
        "effort")

# --- Consult-lane project guard (2000-01-01) -------------------------
# The correspondence is the consult foundation's: the consultation
# protocol (session_mode=consult, and the opinion/consultation task
# kinds that belong to it) runs on the project rooted at
# <host-root>/work/consult -- and only there. The host bridge gates on the
# same root; this guard stops a mismatched create before anything is
# journaled or sent, with the reason on the surface. The project id is
# the operational identifier measured on 2000-01-01 (statev2.sqlite
# projection_projects); if the project is ever recreated, update the
# id here -- the host-side root gate remains the backstop.
CONSULT_PROJECT_ID = os.environ.get(
    "BRIDGES_CONSULT_PROJECT_ID", "00000000-0000-4000-8000-000000000001")
CONSULT_TASK_KINDS = {"opinion", "consultation"}

def _guard_consult_project(task_kind, session_mode, project_id):
    """Refuse a create whose lane and project disagree.

    Why: on 2000-01-01 a token-reduction consultation was created as a
    worker thread on the scratch project (its task kind was already
    "opinion"); it had to be stopped mid-run and rebuilt on the consult
    lane. The mode/project/kind triple is machine-checkable, so the
    mistake is stopped here instead of by convention.
    """
    kind = task_kind.strip().lower() if task_kind else None
    if session_mode == "consult" and project_id != CONSULT_PROJECT_ID:
        raise SystemExit(
            "error: --session-mode consult must target the consult "
            f"project ({CONSULT_PROJECT_ID}), got project "
            f"{project_id!r}; refusing to create")
    if session_mode != "consult" and project_id == CONSULT_PROJECT_ID:
        raise SystemExit(
            "error: the consult project only accepts --session-mode "
            "consult creates; refusing a worker thread on it")
    if kind in CONSULT_TASK_KINDS and session_mode != "consult":
        raise SystemExit(
            f"error: --task {task_kind!r} is a consultation kind: it "
            "must run on the consult lane (--session-mode consult, "
            f"project {CONSULT_PROJECT_ID}, with --consult-case); "
            "refusing to create it as a worker thread")

# --- Integrated t3check (2000-01-01, token-reduction proposal 3) -----
# The window used to spend separate turns on t3check.py brief (before
# sending) and t3check.py sent / lengths (after sending). create and
# dispatch now run the same checks internally and embed the results in
# their JSON output under "t3check". The checks themselves are NOT
# weakened: a brief-check failure on create still stops the send before
# anything is journaled or created; post-send failures are loud (stderr
# banner + ok=False in the output) but never raise, because the send
# already happened and an exception would invite a duplicate retry.
# The manual t3check.py CLI keeps working unchanged. --skip-t3check
# opts out explicitly (mirrors --force on the circuit gate) and is
# journaled at the call site. The consult lane is out of scope: its
# briefs are prose letters gated host-side, not worker briefs.
_T3CHECK_SUMMARY_RE = re.compile(
    r"brief_chars=(\d+) fails=(\d+) warns=(\d+)")

def _t3check_mod():
    import importlib
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("t3check")

def _run_brief_check(brief_file, model, text=None):
    """Run t3check's brief inspection in-process; return (rc, output).

    Equivalent to the manual `t3check.py brief <file> --for-model
    <model>` the window used to run as its own turn. When text is
    given it is inspected instead of the file: callers pass the
    post-injection body (CLI --budget-profile / --wallclock already
    declared in it), because checking the pre-injection file both
    false-warns on declarations the CLI just supplied and misses
    warnings only the injected profile creates (2000-01-01)."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = _t3check_mod().cmd_brief(brief_file, for_model=model,
                                      body=text)
    return rc, buf.getvalue()

def _brief_check_result(brief_file, model, text=None):
    rc, out = _run_brief_check(brief_file, model, text=text)
    m = _T3CHECK_SUMMARY_RE.search(out)
    warnings = [ln[len("WARN: "):] for ln in out.splitlines()
                if ln.startswith("WARN: ")]
    failures = [ln[len("FAIL: "):] for ln in out.splitlines()
                if ln.startswith("FAIL: ")]
    return {"ok": rc == 0, "rc": rc,
            "fails": int(m.group(2)) if m else None,
            "warns": int(m.group(3)) if m else None,
            "mode": _t3check_mod().mode_for_model(model) if model
                    else "standard",
            "warnings": warnings, "failures": failures,
            "output": out}

def _emit_brief_warnings(r):
    """WARN/FAIL lines to stderr. The counts alone are not actionable,
    and discarding the bodies when fails == 0 silently disabled every
    t3check warning in normal operation (2000-01-01)."""
    for w in r.get("warnings") or []:
        print(f"WARN: t3check brief: {w}", file=sys.stderr)
    for f in r.get("failures") or []:
        print(f"FAIL: t3check brief: {f}", file=sys.stderr)

def _t3check_brief_gate(brief_file, model, text=None):
    """Pre-send gate for create: a failed brief check stops the create
    before anything is sent (the manual procedure's fail, mechanized).
    Returns the check result dict on success; warnings ride in the
    result (and on stderr) even when the gate passes."""
    r = _brief_check_result(brief_file, model, text=text)
    if not r["ok"]:
        print(r["output"], file=sys.stderr, end="")
        raise SystemExit(
            "error: t3check brief failed "
            f"(fails={r['fails']}): fix the brief and retry; "
            "nothing was sent. Full output is on stderr. "
            "(Pass --skip-t3check only on an explicit instruction.)")
    _emit_brief_warnings(r)
    return {k: r[k] for k in ("ok", "fails", "warns", "mode",
                              "warnings")}

def _t3check_brief_report(brief_file, model, text=None):
    """Report-only brief check for dispatch: continuation messages are
    not necessarily full briefs, so a failure is surfaced in the output
    instead of blocking the send. Never raises."""
    try:
        r = _brief_check_result(brief_file, model, text=text)
    except Exception as e:
        return {"ok": False, "error": f"brief check raised: {e!s:.200}"}
    if not r["ok"]:
        print("WARN: t3check brief (report-only for dispatch): "
              f"fails={r['fails']} warns={r['warns']}",
              file=sys.stderr)
    _emit_brief_warnings(r)
    return {k: r.get(k) for k in ("ok", "fails", "warns", "mode",
                                  "warnings", "failures")}

def _fetch_thread_messages(tid):
    out = call("t3", f"/thread/{tid}/messages", timeout=120)
    return (out or {}).get("messages", [])

def _journal_model_for_thread(tid, path=None):
    """Destination model of a thread from the dispatch journal's
    create record (kind=done, thread_id, model). Latest wins, so a
    model switch recorded later would override. None when the
    journal has no create record for the thread (pre-journal or
    externally created threads): callers fail open on the model
    name only, never on the hard-block checks themselves."""
    model = None
    try:
        with open(path or _JOURNAL_PATH, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if (isinstance(rec, dict)
                        and rec.get("kind") == "done"
                        and rec.get("thread_id") == tid
                        and rec.get("model")):
                    model = rec["model"]
    except Exception:
        return None
    return model


def _messages_summary(out, tid, state_dir=None):
    """t3 messages --summary (Stage 2, 2000-01-01): full JSON to a
    file, stdout summary <=3KB (excerpt + chars + truncated + path),
    the same I/O boundary as watch_wait / t3 collect. The excerpt is
    the last assistant message sliced by watch_ack.slice_report
    (yoten/conclusion first), trimmed further until the whole
    summary JSON fits 3KB."""
    wa = _watch_ack_mod()
    msgs = (out or {}).get("messages") or []
    state_dir = state_dir or wa.STATE_DIR
    os.makedirs(state_dir, exist_ok=True)
    full_path = os.path.join(state_dir, f"messages-{tid}.json")
    with open(full_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False)
    total_chars = sum(len(m.get("text") or m.get("content") or "")
                      for m in msgs if isinstance(m, dict))
    last_assistant = ""
    for m in reversed(msgs):
        if isinstance(m, dict) and (m.get("role") or m.get("author")) \
                == "assistant":
            last_assistant = m.get("text") or m.get("content") or ""
            break
    sliced = wa.slice_report(last_assistant)
    summary = {"thread_id": tid, "messages": len(msgs),
               "total_chars": total_chars,
               "last_assistant_chars": sliced["report_chars"],
               "excerpt_kind": sliced["excerpt_kind"],
               "truncated": sliced["truncated"],
               "excerpt": sliced["excerpt"],
               "full_path": full_path}
    # The excerpt alone is <=3KB; the envelope must fit too.
    while len(json.dumps(summary, ensure_ascii=False)
              .encode("utf-8")) > 3072 and summary["excerpt"]:
        cut = summary["excerpt"].encode("utf-8")[:-256] \
            .decode("utf-8", "ignore")
        summary["excerpt"] = cut
        summary["truncated"] = True
    return summary

def _t3check_post(tid, sent_text, fetcher=None):
    """Post-send sent/lengths verification against the thread's actual
    messages, comparing the exact text that was sent (which may carry
    an injected budget declaration the brief file does not have).
    check_sent also accepts the declaration-stripped body, which is
    what the host actually delivers for worker runs (2000-01-01:
    verbatim-only comparison failed on every worker create).
    Never raises: the send already happened, so a check problem is
    recorded in the result, not thrown over the completed operation."""
    try:
        msgs = (fetcher or _fetch_thread_messages)(tid)
        tc = _t3check_mod()
        sent = tc.check_sent(msgs, sent_text)
        lengths = tc.check_lengths(msgs)
    except Exception as e:
        print(f"WARN: t3check post-send check could not run: {e}",
              file=sys.stderr)
        return {"ok": False, "error": f"post-send check raised: "
                                       f"{e!s:.200}"}
    ok = bool(sent["ok"] and lengths["ok"])
    if not ok:
        print("WARN: t3check post-send check FAILED: "
              f"sent verbatim_contained={sent['verbatim_contained']} "
              f"(user_messages={sent['user_messages']}), "
              f"lengths max={lengths['max_chars']} "
              f"truncation_suspect={lengths['truncation_suspect']}",
              file=sys.stderr)
    return {"ok": ok, "sent": sent, "lengths": lengths}

def _watch_ack_mod():
    import importlib
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("watch_ack")

def _t3_collect(tid, ordinal=None, ack=False, full=False,
                fetcher=None, runs_fetcher=None, ack_runner=None):
    """回収1コマンド (2000-01-01): 原文保存 + lengths 検査 + 要点抽出
    (+ --ack で ack) を1往復で済ませ、stdout は要点抜粋 3KB 上限 +
    パス + 文字数/切り捨て有無に固定する。旧経路 (t3 messages で
    原文生流入 -> t3check lengths -> watch_ack ack の3往復) の置換。
    --full は判断級の原文直接読み専用の明示指定。
    返り値は (出力 dict, 終了コード)。ack は報告欠落・切り捨て疑い
    (lengths truncation_suspect) のときは実行せず理由を返す
    (誤 ack で完了報告を失わないため。--full でも同じ)。"""
    wa = _watch_ack_mod()
    msgs = (fetcher or _fetch_thread_messages)(tid)
    lengths = _t3check_mod().check_lengths(msgs)
    text = wa.extract_last_report(msgs) or None
    runs = None
    try:
        runs = (runs_fetcher(tid) if runs_fetcher else
                call("t3", f"/thread/{tid}/runs", timeout=60))
    except Exception:
        runs = None
    latest = (runs or {}).get("latest") or {}
    latest_ordinal = latest.get("ordinal")
    eff_ordinal = ordinal if ordinal is not None else latest_ordinal
    out = {"thread_id": tid, "ordinal": eff_ordinal,
           "status": latest.get("status"), "lengths": lengths}
    if ordinal is not None and latest_ordinal is not None \
            and ordinal != latest_ordinal:
        out["ordinal_mismatch"] = {"requested": ordinal,
                                   "latest": latest_ordinal}
    if isinstance((runs or {}).get("stopvalve"), dict):
        out["stopvalve"] = runs["stopvalve"]
    if text is None:
        out["error"] = "no final report text in thread messages"
        out["acked"] = False
        return out, 1
    item = {"thread_id": tid, "ordinal": eff_ordinal}
    wa.attach_report(item, text, dry=False)
    out.update({
        "report_path": item["last_report_path"],
        "report_chars": item["report_chars"],
        "report_bytes": item["report_bytes"],
        "truncated": item["report_truncated"],
        "excerpt_kind": item["excerpt_kind"],
        "excerpt": text if full else item["last_report"],
    })
    here = os.path.dirname(os.path.abspath(__file__))
    out["ack_cmd"] = (f"python3 {os.path.join(here, 'watch_ack.py')} "
                      f"ack {tid}")
    out["acked"] = False
    if not ack:
        return out, 0
    if lengths.get("truncation_suspect"):
        out["ack_refused"] = ("lengths truncation_suspect: 原文が上限"
                              "切り捨ての疑い。report_path を確認して"
                              "から手動 ack すること")
        return out, 1
    if ack_runner is not None:
        rc, ack_out = ack_runner(tid, eff_ordinal)
    else:
        proc = subprocess.run(
            [sys.executable, os.path.join(here, "watch_ack.py"),
             "ack", tid] +
            (["--ordinal", str(eff_ordinal)]
             if eff_ordinal is not None else []),
            capture_output=True, text=True, timeout=120)
        rc = proc.returncode
        ack_out = (proc.stdout + proc.stderr).strip()
    out["acked"] = rc == 0
    out["ack_output"] = ack_out[:500]
    return out, 0 if rc == 0 else 1

def _effort_options(instance, model, effort):
    if effort not in EFFORT_LEVELS:
        raise SystemExit(f"error: --effort must be one of {EFFORT_LEVELS}, "
                         f"got {effort!r}")
    if instance == "<provider-a>Agent":
        if effort == "xhigh" and not any(
                m in (model or "") for m in ("<light-model>", "<strong-model>")):
            raise SystemExit("error: xhigh is <light-model>/<strong-model>-only "
                             "(explicit --effort xhigh, no --task)")
        if effort == "max" and "<strong-model>" not in (model or ""):
            raise SystemExit("error: max is <strong-model>-only "
                             "(explicit --effort max, no --task)")
        return [{"id": "effort", "value": effort},
                {"id": "reasoningEffort", "value": effort}]
    if instance == "<instance-b>":
        return [{"id": "thought_level", "value": effort}]
    return [{"id": "reasoningEffort", "value": effort}]

def _options_map(options):
    out = {}
    if isinstance(options, dict):
        for k, v in options.items():
            out[k] = v.get("value") if isinstance(v, dict) else v
    elif isinstance(options, list):
        for o in options:
            if isinstance(o, dict) and "id" in o:
                out[o["id"]] = o.get("value")
    return out

def _find_selection_options(node, acc):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "modelSelection" and isinstance(v, dict) \
                    and "options" in v:
                acc.update(_options_map(v["options"]))
            else:
                _find_selection_options(v, acc)
    elif isinstance(node, list):
        for v in node:
            _find_selection_options(v, acc)

def _find_selection_identity(node, acc):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "modelSelection" and isinstance(v, dict) \
                    and "options" in v:
                if "model" not in acc:
                    acc["model"] = v.get("model")
                    acc["instanceId"] = v.get("instanceId")
            else:
                _find_selection_identity(v, acc)
    elif isinstance(node, list):
        for v in node:
            _find_selection_identity(v, acc)


def _apply_effort(tid, instance, model, effort):
    """Set the thread's reasoning effort and verify it from the
    state_after the server returns. Raises SystemExit on mismatch, so a
    silent drop to the default (the 2000-01-01 incident) cannot pass
    unnoticed. The model identity in state_after is verified too:
    until 2000-01-01 only the effort options were compared, so a
    report could claim the requested model on effort evidence alone."""
    opts = _effort_options(instance, model, effort)
    cmd = {"type": "thread.model-selection.set", "threadId": tid,
           "modelSelection": {"instanceId": instance, "model": model,
                              "options": opts}}
    out = call("t3", "/command", {"command": cmd}, timeout=300)
    found = {}
    _find_selection_options(out, found)
    expected = {o["id"]: o["value"] for o in opts}
    bad = {k: (v, found.get(k)) for k, v in expected.items()
           if found.get(k) != v}
    if bad:
        raise SystemExit(
            f"error: effort verification failed for thread {tid}: "
            f"expected {expected}, state_after options {found}")
    ident = {}
    _find_selection_identity(out, ident)
    if ident.get("model") is not None and ident["model"] != model:
        raise SystemExit(
            f"error: model verification failed for thread {tid}: "
            f"requested {model}, state_after has {ident['model']}")
    if ident.get("instanceId") is not None \
            and ident["instanceId"] != instance:
        raise SystemExit(
            f"error: instance verification failed for thread {tid}: "
            f"requested {instance}, state_after has "
            f"{ident['instanceId']}")
    return {"effort_verified": effort, "thread_id": tid,
            "model_verified": ident.get("model") == model,
            "option_ids": sorted(expected)}

def proxy():
    p = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if not p:
        raise SystemExit("error: HTTPS_PROXY not set (tunnel proxy unavailable)")
    return re.sub(r":\d+$", ":10000", p.rstrip("/"))

def call(kind, path, body=None, timeout=180):
    if add_surrogate_to_request is None and \
            os.environ.get("BRIDGES_ALLOW_UNAUTH") != "1":
        raise SystemExit(
            "error: dynamic_credentials unavailable "
            f"({_CRED_UNAVAILABLE}); refusing to send "
            "without authentication (set "
            "BRIDGES_ALLOW_UNAUTH=1 only for local "
            "pre-token testing)")
    url = bridge_url(kind, path)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy(), "https": proxy()}))
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    if add_surrogate_to_request is not None:
        try:
            add_surrogate_to_request(req, CREDS[kind], allowed_hosts=[HOST])
        except Exception as _e:
            # Credential surrogate could not be attached: hard fail
            # rather than send unauthenticated (same rationale as the
            # import guard above; BRIDGES_ALLOW_UNAUTH=1 opts out
            # explicitly for local pre-token testing only).
            if os.environ.get("BRIDGES_ALLOW_UNAUTH") != "1":
                raise SystemExit(
                    f"error: no credential surrogate for bridge "
                    f"'{kind}' ({type(_e).__name__}); refusing to send "
                    f"without authentication")
            _warn_unauth(kind)
    else:
        _warn_unauth(kind)
    try:
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")
        raise SystemExit(f"error: HTTP {e.code}: {txt[:400]}")

def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd, rest = a[0], a[1:]
    if cmd == "t3":
        sub = rest[0]
        if sub == "create":
            def _flag(name):
                if name not in rest:
                    raise SystemExit(f"t3 create requires {name} <value>")
                return rest[rest.index(name) + 1]
            with open(_flag("--file"), encoding="utf-8") as fh:
                text = fh.read()
            # Before anything is sent or journaled: a contradiction
            # must stop the create, not leave a thread with a brief
            # that disagrees with the declared profile.
            _create_mode = _session_mode_of(
                rest, _opt_value(rest, "--file"))
            text = _declare_budget_in_text(
                rest, text, require=_create_mode == "worker")
            work_key = (_flag("--work-key")
                        if "--work-key" in rest else None)
            # Parsed before anything is sent: a missing value must fail
            # here, not after the thread already exists.
            _watch_origin = _opt_value(rest, "--origin")
            _watch_label = _opt_value(rest, "--watch-label")
            _watch_delivery = _delivery_mode_of(
                rest, _opt_value(rest, "--file"))
            raw_model = _flag("--model")
            model, model_note = _normalize_model(raw_model)
            if model_note:
                print(f"note: model normalized: {model_note}",
                      file=sys.stderr)
            body = {"project_id": _flag("--project"),
                    "title": _flag("--title"),
                    "instance_id": _flag("--instance"),
                    "model": model,
                    "text": text}
            # Declare the session mode explicitly so the bridge gates
            # (scaffold prepend / consult guards) never depend on the
            # server-side default. Consult creates also carry the case id.
            body["session_mode"] = _session_mode_of(
                rest, _opt_value(rest, "--file"))
            if "--consult-case" in rest:
                body["consult_case_id"] = _flag("--consult-case")
            if "--source-consult" in rest:
                body["source_consult_id"] = _flag("--source-consult")
            _guard_model_instance(raw_model, model, model_note,
                                  body["instance_id"])
            if "--options" in rest:
                body["options"] = json.loads(_flag("--options"))
            task_kind = _flag("--task") if "--task" in rest else None
            explicit_effort = (_flag("--effort")
                               if "--effort" in rest else None)
            # The task mapping decides; raises before anything is
            # created when --task/--effort are missing or disagree.
            effort = _effort_for_task(task_kind, explicit_effort)
            # Lane/project agreement (consult guard): raises before
            # anything is journaled or created when a consultation is
            # aimed at the wrong project (2000-01-01).
            _guard_consult_project(task_kind, body["session_mode"],
                                   body["project_id"])
            # validate before creating anything
            eopts = _effort_options(body["instance_id"],
                                    body["model"], effort)
            eids = {o["id"] for o in eopts}
            merged = [o for o in body.get("options", [])
                      if not (isinstance(o, dict)
                              and o.get("id") in eids)]
            merged.extend(eopts)
            body["options"] = merged
            # Integrated t3check (2000-01-01): the pre-send brief
            # inspection runs here, before the circuit gate, the
            # journal and the create itself, so a failed brief stops
            # the send with nothing created. Consult creates are
            # exempt (prose letters, gated host-side).
            _skip_t3check = "--skip-t3check" in rest
            _t3check_brief = None
            if _skip_t3check:
                print("note: t3check integration skipped "
                      "(--skip-t3check)", file=sys.stderr)
            elif body["session_mode"] not in ("consult", "bare"):
                # Consult letters and bare minimal runs are not
                # briefs; the brief inspection does not apply.
                _t3check_brief = _t3check_brief_gate(
                    _flag("--file"), body["model"], text=text)
            _circuit_gate(body["instance_id"], _priority_of(rest),
                          "--force" in rest)
            # Idempotency: a deterministic client_request_id makes a
            # retried create (connection drop, window restart) hit the
            # bridge's dedupe instead of spawning a duplicate thread.
            # --client-request-id overrides it when a genuinely new
            # thread is wanted for identical content.
            client_request_id = (
                _flag("--client-request-id")
                if "--client-request-id" in rest else
                "muse-" + hashlib.sha256(
                    (body["project_id"] + "\n" + body["title"] + "\n"
                     + body["instance_id"] + "\n" + body["model"]
                     + "\n" + str(effort) + "\n" + text
                     ).encode("utf-8")).hexdigest()[:32])
            body["client_request_id"] = client_request_id
            _key = uuid.uuid4().hex[:12]
            intent_rec = {"kind": "intent", "key": _key, "op": "create",
                          "title": body["title"], "brief": _flag("--file"),
                          "instance_id": body["instance_id"],
                          "model": body["model"],
                          "task": task_kind, "effort": effort,
                          "work_key": work_key,
                          "priority": _priority_of(rest),
                          "budget_profile":
                              _budget_profile_of(rest)
                              or _body_budget_profile(text) or "S",
                          "t3check_skipped": _skip_t3check,
                          "client_request_id": client_request_id}
            if model_note:
                intent_rec["model_as_given"] = raw_model
            _journal(intent_rec)
            try:
                out = call("t3", "/thread/create", body, timeout=300)
            except BaseException as e:
                _journal({"kind": "note", "key": _key,
                          "note": f"create raised: {e!s:.200}"})
                raise
            if isinstance(out, dict) and out.get("thread_id"):
                _journal({"kind": "done", "key": _key,
                          "title": body["title"],
                          "thread_id": out["thread_id"],
                          "instance_id": body["instance_id"],
                          "model": body["model"],
                          "work_key": work_key})
            else:
                _journal({"kind": "note", "key": _key,
                          "note": "create returned no thread_id: "
                                  + json.dumps(out, ensure_ascii=False)[:200]})
            if isinstance(out, dict) and out.get("deduped"):
                # The bridge recognized client_request_id and returned
                # the earlier create's result. Surface it instead of
                # silently treating the reused thread as brand new.
                print("note: create deduped by bridge: existing thread "
                      f"{out.get('thread_id')} reused "
                      f"(client_request_id {client_request_id})",
                      file=sys.stderr)
                _journal({"kind": "note", "key": _key,
                          "note": "create deduped by bridge: thread "
                                  f"{out.get('thread_id')} reused "
                                  f"(client_request_id "
                                  f"{client_request_id})"})
            if _response_ok(out) and out.get("thread_id"):
                _fp = _auto_watch(out["thread_id"],
                                  _watch_label or body["title"],
                                  f"cr:{client_request_id}", 0,
                                  origin=_watch_origin,
                                  no_wait="--no-wait" in rest,
                                  deduped=bool(out.get("deduped")),
                                  delivery_mode=_watch_delivery)
                if _fp is not None:
                    # First key on purpose: the output is long, and a
                    # notice buried at the end is the one that gets missed.
                    out = {"fastpath": _fp, **out}
            if _response_ok(out) and out.get("thread_id"):
                # Integrated t3check, post-send half (2000-01-01):
                # sent verbatim + lengths against the new thread,
                # embedded in the output instead of separate turns.
                if _skip_t3check:
                    out = {**out, "t3check":
                           {"skipped": "--skip-t3check"}}
                elif body["session_mode"] == "consult":
                    out = {**out, "t3check":
                           {"skipped": "consult lane"}}
                else:
                    _post = _t3check_post(out["thread_id"], text)
                    out = {**out, "t3check":
                           {"brief": _t3check_brief, "post": _post}}
                    if not _post["ok"]:
                        _journal({"kind": "note", "key": _key,
                                  "note": "t3check post-send check "
                                          "failed on create: "
                                          + json.dumps(
                                              _post,
                                              ensure_ascii=False)[:200]})
            if model_note and isinstance(out, dict):
                out = {**out, "model_normalized": model_note}
            print(json.dumps(out, ensure_ascii=False, indent=1))
            if effort is not None and isinstance(out, dict) \
                    and out.get("thread_id"):
                if out.get("effort_verified") is True:
                    # The bridge already read the selection back from
                    # the state DB and confirmed every requested option
                    # matches; the extra /command round-trip that
                    # _apply_effort performs is unnecessary. On False
                    # or a missing field (older bridge), fall through to
                    # the local re-set + verify below.
                    _journal({"kind": "note", "key": _key,
                              "note": "effort verified by bridge: "
                                      f"{effort}"})
                    print(json.dumps(
                        {"effort_verified": effort,
                         "thread_id": out["thread_id"],
                         "via": "bridge"}, ensure_ascii=False))
                else:
                    verdict = _apply_effort(out["thread_id"],
                                            body["instance_id"],
                                            body["model"], effort)
                    _journal({"kind": "note", "key": _key,
                              "note": f"effort verified: {effort}"})
                    print(json.dumps(verdict, ensure_ascii=False))
            return
        if sub == "runs-batch":
            ids = rest[1:]
            if not ids:
                raise SystemExit(
                    "t3 runs-batch requires at least one thread_id")
            out = call("t3", "/threads/runs", {"thread_ids": ids},
                       timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return
        if sub == "queued-stale":
            # 滞留 queued の検知。後始末は queued-cancel / queued-promote。
            min_age = 900
            if "--min-age-sec" in rest:
                min_age = float(rest[rest.index("--min-age-sec") + 1])
            out = call("t3", "/threads/queued-stale",
                       {"min_age_sec": min_age}, timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return
        if sub in ("queued-cancel", "queued-promote"):
            if len(rest) < 3:
                raise SystemExit(
                    f"t3 {sub} requires <thread_id> <run_id>"
                    + (" <target_run_id>" if sub == "queued-promote"
                       else ""))
            if sub == "queued-cancel":
                cmd = {"type": "queued-run.cancel",
                       "threadId": rest[1], "runId": rest[2]}
            else:
                if len(rest) < 4:
                    raise SystemExit(
                        "t3 queued-promote requires <thread_id> "
                        "<queued_run_id> <target_run_id>")
                cmd = {"type": "queued-message.promote-to-steer",
                       "threadId": rest[1], "queuedRunId": rest[2],
                       "targetRunId": rest[3]}
            out = call("t3", "/command", {"command": cmd}, timeout=300)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return
        if sub == "poll":
            pairs = []
            wait = 50
            last_report = False
            args = rest[1:]
            i = 0
            while i < len(args):
                tok = args[i]
                if tok == "--wait":
                    if i + 1 >= len(args):
                        raise SystemExit("t3 poll requires --wait <seconds>")
                    wait = int(args[i + 1])
                    i += 2
                elif tok == "--last-report":
                    last_report = True
                    i += 1
                elif tok.startswith("--"):
                    raise SystemExit(f"unknown t3 poll option: {tok}")
                else:
                    pid, _, ord_s = tok.partition(":")
                    pairs.append({"thread_id": pid,
                                  "known_ordinal": int(ord_s or 0)})
                    i += 1
            if not pairs:
                raise SystemExit(
                    "t3 poll requires at least one "
                    "<thread_id>:<known_ordinal>")
            body = {"threads": pairs, "wait_sec": wait,
                    "include_last_report": last_report}
            # The bridge holds the response for the whole wait; the
            # client timeout has to outlast it or every long-poll
            # would surface as a read timeout instead of timed_out.
            out = call("t3", "/threads/poll", body, timeout=wait + 120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return
        if sub == "settle-check":
            ids = rest[1:]
            if not ids:
                raise SystemExit(
                    "t3 settle-check requires at least one thread_id")
            if len(ids) > 50:
                raise SystemExit(
                    "t3 settle-check accepts at most 50 thread_ids "
                    "per call (bridge contract); split the batch")
            out = call("t3", "/threads/settle-check",
                       {"thread_ids": ids}, timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return
        if sub == "stopvalve-records":
            limit = (rest[rest.index("--limit") + 1]
                     if "--limit" in rest else "50")
            out = call("t3", "/stopvalve/records?limit="
                       + urllib.parse.quote(limit), timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return
        tid = rest[1]
        if sub == "collect":
            _ord = None
            if "--ordinal" in rest:
                try:
                    _ord = int(rest[rest.index("--ordinal") + 1])
                except (IndexError, ValueError):
                    raise SystemExit(
                        "t3 collect --ordinal requires an integer")
            _out, _rc = _t3_collect(tid, ordinal=_ord,
                                    ack="--ack" in rest,
                                    full="--full" in rest)
            print(json.dumps(_out, ensure_ascii=False))
            if _rc:
                raise SystemExit(_rc)
        elif sub == "messages":
            q = {}
            if "--after" in rest:
                q["after"] = rest[rest.index("--after") + 1]
            if "--limit" in rest:
                q["limit"] = rest[rest.index("--limit") + 1]
            path = f"/thread/{tid}/messages"
            if q:
                path += "?" + urllib.parse.urlencode(q)
            out = call("t3", path, timeout=120)
            if "--summary" in rest:
                print(json.dumps(_messages_summary(out, tid),
                                 ensure_ascii=False))
            else:
                print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "runs":
            out = call("t3", f"/thread/{tid}/runs", timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "final-report":
            path = f"/thread/{tid}/final-report"
            if "--ordinal" in rest:
                path += "?ordinal=" + urllib.parse.quote(
                    rest[rest.index("--ordinal") + 1])
            out = call("t3", path, timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "stopvalve":
            out = call("t3", f"/stopvalve/thread/{tid}", timeout=120)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "effort":
            def _ef(name):
                if name not in rest:
                    raise SystemExit(f"t3 effort requires {name} <value>")
                return rest[rest.index(name) + 1]
            _emodel, _enote = _normalize_model(_ef("--model"))
            if _enote:
                print(f"note: model normalized: {_enote}",
                      file=sys.stderr)
            verdict = _apply_effort(tid, _ef("--instance"),
                                    _emodel, _ef("--set"))
            print(json.dumps(verdict, ensure_ascii=False))
        elif sub == "dispatch":
            if "--file" not in rest:
                raise SystemExit("t3 dispatch requires --file <path>")
            # 差し戻しの数え方（2000-01-01 導入、2000-01-01 第2弾A1で改訂）:
            # 格上げ判定で数えるのは窓口または CI が弾いて差し戻した回数だけ。
            # --kind は必須にし、差し戻しを correction-ci（CI が弾いた）と
            # correction-review（窓口・レビューが弾いた）に分ける。実施者が
            # 提出前に自分で直した自己修正は run の内側でジャーナルに現れない
            # ため構造的に数に入らない。段階作業の次ステップは continuation。
            # 無指定だった頃の unspecified は新規記録では廃止した（必須化
            # しなければ差し戻しの 73% が数えられないままになるため）。
            if "--kind" not in rest:
                raise SystemExit(
                    "t3 dispatch requires --kind "
                    "<continuation|correction-ci|correction-review> "
                    "(mandatory since 2000-01-01 so every bounce is "
                    "counted; 'unspecified' is no longer recorded)")
            _ki = rest.index("--kind")
            if _ki + 1 >= len(rest):
                raise SystemExit("t3 dispatch --kind requires a value: "
                                 "continuation|correction-ci|"
                                 "correction-review")
            dispatch_kind = rest[_ki + 1]
            if dispatch_kind not in DISPATCH_KINDS:
                raise SystemExit(
                    "t3 dispatch --kind must be one of "
                    + "|".join(DISPATCH_KINDS)
                    + f", got {dispatch_kind!r}")
            work_key = None
            if "--work-key" in rest:
                _wi = rest.index("--work-key")
                if _wi + 1 >= len(rest):
                    raise SystemExit(
                        "t3 dispatch --work-key requires a value "
                        "(e.g. <app>#<n> or issue#<n>)")
                work_key = rest[_wi + 1]
            _watch_origin = _opt_value(rest, "--origin")
            _watch_label = _opt_value(rest, "--watch-label")
            _watch_delivery = _delivery_mode_of(
                rest, _opt_value(rest, "--file"))
            with open(rest[rest.index("--file") + 1],
                      encoding="utf-8") as fh:
                text = fh.read()
            text = _declare_budget_in_text(rest, text)
            # Destination model from the journal's create record
            # (Stage 2, 2000-01-01): the brief check now runs in the
            # thread's actual mode instead of always standard.
            _dispatch_model = _journal_model_for_thread(tid)
            # Lightweight hard block (Stage 2): the brief check as a
            # whole stays report-only for dispatch, but a VM-local
            # path and >100K chars stop the send before journaling.
            if "--skip-t3check" not in rest:
                _hard = _t3check_mod().dispatch_hard_block_reasons(text)
                if _hard:
                    print(json.dumps(
                        {"sent": False,
                         "code": "dispatch_hard_block",
                         "thread_id": tid,
                         "model": _dispatch_model,
                         "reasons": _hard,
                         "fix_hint": "直して再送すること。"
                         "意図的な例外は --skip-t3check"
                         "（ジャーナルに残る）"},
                        ensure_ascii=False, indent=1))
                    print("blocked: " + " / ".join(_hard),
                          file=sys.stderr)
                    raise SystemExit(1)
            # Integrated t3check (2000-01-01): report-only brief
            # check. A dispatch file is not necessarily a full brief,
            # so unlike create this never blocks the send (the two
            # hard-block points above excepted); the result rides in
            # the output's "t3check" key.
            _t3check_brief = None
            if "--skip-t3check" not in rest:
                _t3check_brief = _t3check_brief_report(
                    rest[rest.index("--file") + 1], _dispatch_model,
                    text=text)
            # Circuit breaker: resolve the thread's provider from its
            # latest run; unknown provider fails open inside the gate.
            _provider = None
            # Latest ordinal BEFORE this dispatch: the Fast Path waiter
            # must ignore every run up to it. None = could not be read.
            _pre_ordinal = None
            _latest = {}
            _runs_sv = None
            try:
                _runs = call("t3", f"/thread/{tid}/runs", timeout=30)
                _latest = (_runs or {}).get("latest") or {}
                _runs_sv = (_runs or {}).get("stopvalve")
                _provider = _latest.get("provider")
                if isinstance(_runs, dict):
                    _o = _latest.get("ordinal")
                    _pre_ordinal = (_o if isinstance(_o, int)
                                    else (0 if not _latest else None))
            except Exception:
                _provider = None
                _pre_ordinal = None
            # Failed/stopped-run continuation block. The client-side
            # check only fires for stop-valve-registered threads (the
            # runs response carries the summary); consult threads have
            # no summary and stay dispatchable here. The bridge server
            # re-checks authoritatively for every non-consult thread,
            # so an unreadable runs response fails open here, not open
            # overall.
            _allow_failed = "--allow-failed-continuation" in rest
            _block = (_failed_continuation_block(_latest, _runs_sv)
                      if _runs_sv else None)
            if _block and not _allow_failed:
                print(json.dumps(_block, ensure_ascii=False, indent=1))
                print("blocked: " + _block["fix_hint"], file=sys.stderr)
                raise SystemExit(1)
            if _block and _allow_failed:
                print("WARN: --allow-failed-continuation で失敗・停止"
                      f"直後 run (status={_block['latest_status']}) へ"
                      "継続 dispatch する", file=sys.stderr)
            _circuit_gate(_provider, _priority_of(rest),
                          "--force" in rest)
            _key = uuid.uuid4().hex[:12]
            _journal({"kind": "intent", "key": _key, "op": "dispatch",
                      "thread_id": tid, "chars": len(text),
                      "dispatch_kind": dispatch_kind,
                      "work_key": work_key,
                      "priority": _priority_of(rest),
                      "budget_profile": _budget_profile_of(rest),
                      "t3check_skipped": "--skip-t3check" in rest,
                      "allow_failed_continuation": _allow_failed,
                      "brief": rest[rest.index("--file") + 1]})
            _warn_if_stale_continuation(tid)
            _ctx_warn = _continuation_context_warning(_pre_ordinal)
            if _ctx_warn:
                print(_ctx_warn, file=sys.stderr)
            try:
                _dispatch_body = {"text": text}
                if _allow_failed:
                    _dispatch_body["allow_failed_continuation"] = True
                out = call("t3", f"/thread/{tid}/dispatch",
                           _dispatch_body, timeout=300)
            except BaseException as e:
                _journal({"kind": "note", "key": _key,
                          "note": f"dispatch raised: {e!s:.200}"})
                raise
            _journal({"kind": "done", "key": _key, "thread_id": tid})
            if _response_ok(out):
                _fp = _auto_watch(tid,
                                  _watch_label
                                  or _ledger_label(tid) or work_key
                                  or f"dispatch {dispatch_kind} {tid[:8]}",
                                  (f"run:{tid}:{_pre_ordinal + 1}"
                                   if _pre_ordinal is not None
                                   else f"dispatch:{_key}"),
                                  _pre_ordinal,
                                  origin=_watch_origin,
                                  no_wait="--no-wait" in rest,
                                  delivery_mode=_watch_delivery)
                if _fp is not None:
                    if isinstance(out, dict):
                        out = {"fastpath": _fp, **out}
                    else:
                        print(json.dumps({"fastpath": _fp},
                                         ensure_ascii=False))
            if _response_ok(out):
                # Integrated t3check, post-send half (2000-01-01):
                # sent verbatim + lengths, embedded in the output.
                if "--skip-t3check" in rest:
                    _t3 = {"skipped": "--skip-t3check"}
                else:
                    _post = _t3check_post(tid, text)
                    _t3 = {"brief_report": _t3check_brief,
                           "post": _post}
                    if not _post["ok"]:
                        _journal({"kind": "note", "key": _key,
                                  "note": "t3check post-send check "
                                          "failed on dispatch: "
                                          + json.dumps(
                                              _post,
                                              ensure_ascii=False)[:200]})
                if isinstance(out, dict):
                    out = {**out, "t3check": _t3}
                else:
                    print(json.dumps({"t3check": _t3},
                                     ensure_ascii=False))
            if dispatch_kind in ("correction-ci", "correction-review"):
                # Count this chain's bounces automatically (the intent
                # above is already in the journal, so the count
                # includes this dispatch) instead of relying on a
                # manual dispatch_journal.py count that gets forgotten.
                counts = _count_corrections(work_key=work_key,
                                            thread_id=tid)
                if isinstance(out, dict):
                    out = {**out, "corrections": counts}
                else:
                    print(json.dumps({"corrections": counts},
                                     ensure_ascii=False))
                if counts["escalation_recommended"]:
                    print(
                        "WARN: 差し戻し累積が格上げ閾値に到達 "
                        f"(chain={counts['chain']} "
                        f"correction-review={counts['correction_review']} "
                        "correction-ci(実効・旧correction合算)="
                        f"{counts['correction_ci_effective']})。"
                        "格上げ（<light-model>→<mid-model> 等）を検討すること",
                        file=sys.stderr)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "settle":
            out = call("t3", f"/thread/{tid}/settle", {}, timeout=300)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "cmd":
            if "--file" not in rest:
                raise SystemExit("t3 cmd requires --file <path>")
            with open(rest[rest.index("--file") + 1],
                      encoding="utf-8") as fh:
                cmd = json.load(fh)
            if not any(k in cmd for k in
                       ("threadId", "sourceThreadId", "targetThreadId",
                        "projectId")):
                cmd["threadId"] = tid
            out = call("t3", "/command", {"command": cmd}, timeout=300)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub in ("archive", "unarchive", "unsettle", "unsnooze",
                     "pin", "unpin", "mark-unread", "visit", "stop",
                     "snooze", "auto-settle", "rename", "metadata",
                     "runtime-mode", "interaction-mode", "model",
                     "switch", "fork", "dismiss-input",
                     "accept-delivery", "reorder"):
            def _f(name):
                if name not in rest:
                    raise SystemExit(f"t3 {sub} requires {name} <value>")
                return rest[rest.index(name) + 1]
            simple = {"archive": "thread.archive",
                      "unarchive": "thread.unarchive",
                      "pin": "thread.pin",
                      "unpin": "thread.unpin",
                      "mark-unread": "thread.mark-unread",
                      "visit": "thread.visit",
                      "stop": "thread.stop"}
            if sub in simple:
                cmd = {"type": simple[sub], "threadId": tid}
            elif sub == "unsettle":
                cmd = {"type": "thread.unsettle", "threadId": tid,
                       "reason": "user"}
            elif sub == "unsnooze":
                cmd = {"type": "thread.unsnooze", "threadId": tid,
                       "reason": "user"}
            elif sub == "snooze":
                cmd = {"type": "thread.snooze", "threadId": tid,
                       "snoozedUntil": _f("--until")}
            elif sub == "auto-settle":
                if "--off" in rest:
                    enabled = False
                elif "--on" in rest:
                    enabled = True
                else:
                    raise SystemExit("t3 auto-settle requires --on/--off")
                cmd = {"type": "thread.auto-settle.set",
                       "threadId": tid, "enabled": enabled}
            elif sub == "rename":
                cmd = {"type": "thread.metadata.update",
                       "threadId": tid, "title": _f("--title")}
            elif sub == "metadata":
                with open(_f("--file"), encoding="utf-8") as fh:
                    fields = json.load(fh)
                cmd = {"type": "thread.metadata.update",
                       "threadId": tid}
                cmd.update(fields)
            elif sub == "runtime-mode":
                cmd = {"type": "thread.runtime-mode.set",
                       "threadId": tid, "runtimeMode": _f("--mode")}
            elif sub == "interaction-mode":
                cmd = {"type": "thread.interaction-mode.set",
                       "threadId": tid, "interactionMode": _f("--mode")}
            elif sub in ("model", "switch"):
                _smodel, _snote = _normalize_model(_f("--model"))
                if _snote:
                    print(f"note: model normalized: {_snote}",
                          file=sys.stderr)
                sel = {"instanceId": _f("--instance"),
                       "model": _smodel}
                if "--options" in rest:
                    sel["options"] = json.loads(_f("--options"))
                cmd = {"type": "thread.model-selection.set"
                       if sub == "model" else "provider.switch",
                       "threadId": tid, "modelSelection": sel}
            elif sub == "fork":
                target_id = str(uuid.uuid4())
                print(f"targetThreadId: {target_id}")
                cmd = {"type": "thread.fork", "sourceThreadId": tid,
                       "targetThreadId": target_id,
                       "sourcePoint": json.loads(_f("--source-point"))}
                if "--title" in rest:
                    cmd["title"] = _f("--title")
            elif sub == "dismiss-input":
                cmd = {"type": "thread.user-input.dismiss",
                       "threadId": tid, "requestId": _f("--request")}
            elif sub == "accept-delivery":
                cmd = {"type": "notification.delivery.accept",
                       "threadId": tid, "messageId": _f("--message")}
            elif sub == "reorder":
                cmd = {"type": "thread.active.reorder"
                       if "--active" in rest else "thread.pin.reorder",
                       "threadId": tid, "orderKey": _f("--order-key")}
            out = call("t3", "/command", {"command": cmd}, timeout=300)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "project-create":
            # Live since 2000-01-01: POST /project/create on the host
            # bridge (root allowlist, idempotent reuse of an existing
            # root). project.update/delete are still not implemented.
            def _pc(name):
                if name not in rest:
                    raise SystemExit(
                        f"t3 project-create requires {name} <value>")
                return rest[rest.index(name) + 1]
            body = {"title": _pc("--title"), "root": _pc("--root")}
            if "--create-root" in rest:
                body["create_root"] = True
            out = call("t3", "/project/create", body, timeout=300)
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif sub == "project-update":
            raise SystemExit(
                "project update is not supported via the bridge "
                "(project.update has no bridge endpoint yet). Use "
                "the T3 UI instead.")
        else:
            raise SystemExit(f"unknown t3 subcommand: {sub}")
    else:
        raise SystemExit(f"unknown command: {cmd}")

if __name__ == "__main__":
    main()
