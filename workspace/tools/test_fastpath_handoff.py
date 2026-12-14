#!/usr/bin/env python3
"""Fast Path 待ち受け起動漏れ防止（2000-01-01）のテスト。

bridges.py は waiter を起動しない（2000-01-01 代替案B）。その前提のまま、
create／dispatch の出力 JSON 先頭に「そのまま背景 exec できる起動コマンド」と
警告を載せ、起動漏れを起きにくくする仕組みを検証する。ネットワークと
~/hooks/state には触れない（call・register・状態ディレクトリは差し替える）。

- bridges._auto_watch が返す fastpath dict（コマンド・警告・必須フラグ）
- create／dispatch の CLI 経路で、出力 JSON と stderr の両方に出ること
- origin 欠落は止めずに警告、waiter 不要の delivery_mode は警告なし
- watch_wait.py の二重起動ガードと --check-lease
- fastpath_stats.py の no_waiter 内訳
"""
import contextlib
import importlib.util
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
BRIDGES_DIR = TOOLS / "bridges"


def _load(name, path):
    if str(BRIDGES_DIR) not in sys.path:
        sys.path.insert(0, str(BRIDGES_DIR))
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bridges = _load("bridges_fp", BRIDGES_DIR / "bridges.py")

BRIEF = "## 目的\nx\n"


def _brief_file():
    fh = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                     encoding="utf-8")
    fh.write(BRIEF)
    fh.close()
    return fh.name


class HandoffTest(unittest.TestCase):
    """_auto_watch が返す fastpath dict の中身。"""

    def setUp(self):
        self.state = tempfile.mkdtemp()
        p = mock.patch.object(bridges, "_WATCH_STATE_DIR", self.state)
        p.start()
        self.addCleanup(p.stop)
        r = mock.patch.object(bridges, "_watch_register",
                              lambda *a, **k: True)
        r.start()
        self.addCleanup(r.stop)

    def fp(self, **kw):
        args = dict(tid="tid-1", label="my label", run_key="rk",
                    after_ordinal=3, origin="chat-9", delivery_mode=None)
        args.update(kw)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            fp = bridges._auto_watch(
                args["tid"], args["label"], args["run_key"],
                args["after_ordinal"], origin=args["origin"],
                delivery_mode=args["delivery_mode"])
        return fp, err.getvalue()

    def test_command_is_complete_and_shell_safe(self):
        fp, err = self.fp(label="a b'c")
        self.assertTrue(fp["required"])
        argv = shlex.split(fp["waiter_cmd"])
        self.assertEqual(argv[0], "python3")
        self.assertTrue(argv[1].endswith("watch_wait.py"))
        opts = dict(zip(argv[2::2], argv[3::2]))
        self.assertEqual(opts["--thread"], "tid-1")
        self.assertEqual(opts["--after-ordinal"], "3")
        self.assertEqual(opts["--label"], "a b'c")
        self.assertEqual(opts["--origin"], "chat-9")
        self.assertEqual(opts["--max-wait"], "3600")
        self.assertEqual(opts["--grace"], "90")
        self.assertNotIn("--detached", argv)
        self.assertIn(fp["waiter_cmd"], err)

    def test_origin_missing_warns_in_json_and_stderr_without_command(self):
        fp, err = self.fp(origin=None)
        self.assertTrue(fp["required"])
        self.assertTrue(fp["origin_missing"])
        self.assertIsNone(fp["waiter_cmd"])
        self.assertIn("--origin <chat_id>", fp["waiter_cmd_template"])
        self.assertTrue(any("origin" in w for w in fp["warnings"]))
        self.assertIn("origin", err)
        self.assertIn("WARN", err)

    def test_after_ordinal_unknown_gives_no_command(self):
        fp, err = self.fp(after_ordinal=None)
        self.assertIsNone(fp["waiter_cmd"])
        self.assertTrue(any("after-ordinal" in w for w in fp["warnings"]))

    def test_register_failure_is_loud(self):
        with mock.patch.object(bridges, "_watch_register",
                               lambda *a, **k: False):
            fp, err = self.fp()
        self.assertFalse(fp["registered"])
        self.assertTrue(any("register" in w for w in fp["warnings"]))

    def test_pipeline_modes_need_no_waiter_and_no_warning(self):
        for mode in ("pipeline_internal", "milestone_only"):
            fp, err = self.fp(origin=None, delivery_mode=mode)
            self.assertFalse(fp["required"])
            self.assertIsNone(fp["waiter_cmd"])
            self.assertEqual(fp["warnings"], [])
            self.assertNotIn("WARN", err)

    def test_issued_log_records_origin_missing_and_cmd(self):
        self.fp(origin=None)
        self.fp(tid="tid-2")
        path = os.path.join(self.state, "fastpath-issued.jsonl")
        with open(path, encoding="utf-8") as fh:
            recs = [json.loads(line) for line in fh]
        by = {r["thread_id"]: r for r in recs}
        self.assertTrue(by["tid-1"]["origin_missing"])
        self.assertFalse(by["tid-1"]["waiter_cmd_issued"])
        self.assertFalse(by["tid-2"]["origin_missing"])
        self.assertTrue(by["tid-2"]["waiter_cmd_issued"])

    def test_registration_is_called_once(self):
        calls = []
        with mock.patch.object(bridges, "_watch_register",
                               lambda *a, **k: calls.append(a) or True):
            self.fp()
        self.assertEqual(len(calls), 1)


class CliTest(unittest.TestCase):
    """create／dispatch の CLI 経路。出力 JSON の先頭キーと stderr。"""

    CREATE = ["t3", "create", "--file", "@F", "--project", "p-1",
              "--title", "t", "--instance", "<provider-a>Agent", "--model",
              "<provider-a>-<light-model>", "--task", "design",
              "--skip-t3check", "--session-mode", "bare"]
    DISPATCH = ["t3", "dispatch", "tid-1", "--file", "@F",
                "--kind", "continuation", "--skip-t3check"]

    def run_cli(self, argv, pre_ordinal=4):
        path = _brief_file()
        argv = [a.replace("@F", path) for a in argv]
        state = tempfile.mkdtemp()

        def fake_call(svc, p, body=None, timeout=None):
            if p == "/thread/create":
                return {"ok": True, "thread_id": "tid-new",
                        "effort_verified": True}
            if p.endswith("/runs"):
                if pre_ordinal is None:
                    return {"latest": {"provider": "<provider-a>Agent"}}
                return {"latest": {"provider": "<provider-a>Agent",
                                   "ordinal": pre_ordinal}}
            return {"ok": True}

        out_buf, err_buf = io.StringIO(), io.StringIO()
        code = 0
        with mock.patch.object(sys, "argv", ["bridges.py"] + argv), \
             mock.patch.object(bridges, "call", fake_call), \
             mock.patch.object(bridges, "_journal", lambda rec: None), \
             mock.patch.object(bridges, "_circuit_gate",
                               lambda *a, **k: None), \
             mock.patch.object(bridges, "_effort_options",
                               lambda *a, **k: []), \
             mock.patch.object(bridges, "_guard_model_instance",
                               lambda *a, **k: None), \
             mock.patch.object(bridges, "_guard_consult_project",
                               lambda *a, **k: None), \
             mock.patch.object(bridges, "_t3check_post",
                               lambda *a, **k: {"ok": True}), \
             mock.patch.object(bridges, "_warn_if_stale_continuation",
                               lambda *a, **k: None), \
             mock.patch.object(bridges, "_WATCH_STATE_DIR", state), \
             mock.patch.object(bridges, "_watch_register",
                               lambda *a, **k: True), \
             contextlib.redirect_stdout(out_buf), \
             contextlib.redirect_stderr(err_buf):
            try:
                bridges.main()
            except SystemExit as e:
                code = e.code if e.code is not None else 0
        return code, out_buf.getvalue(), err_buf.getvalue()

    @staticmethod
    def first(out):
        return json.JSONDecoder().raw_decode(out.strip())[0]

    def test_create_with_origin_has_command_first(self):
        code, out, err = self.run_cli(self.CREATE + ["--origin", "chat-9"])
        self.assertEqual(code, 0, err)
        first = self.first(out)
        self.assertEqual(list(first)[0], "fastpath")
        argv = shlex.split(first["fastpath"]["waiter_cmd"])
        opts = dict(zip(argv[2::2], argv[3::2]))
        self.assertEqual(opts["--thread"], "tid-new")
        self.assertEqual(opts["--after-ordinal"], "0")
        self.assertEqual(opts["--origin"], "chat-9")
        self.assertIsNone(first["fastpath"]["warnings"] or None)

    def test_dispatch_with_origin_uses_pre_dispatch_ordinal(self):
        code, out, err = self.run_cli(self.DISPATCH + ["--origin", "chat-9"],
                                      pre_ordinal=4)
        self.assertEqual(code, 0, err)
        first = self.first(out)
        argv = shlex.split(first["fastpath"]["waiter_cmd"])
        opts = dict(zip(argv[2::2], argv[3::2]))
        self.assertEqual(opts["--thread"], "tid-1")
        self.assertEqual(opts["--after-ordinal"], "4")

    def test_create_without_origin_still_sends_and_warns_both_places(self):
        code, out, err = self.run_cli(self.CREATE)
        self.assertEqual(code, 0, err)
        first = self.first(out)
        self.assertEqual(first["thread_id"], "tid-new")
        self.assertTrue(first["fastpath"]["origin_missing"])
        self.assertIsNone(first["fastpath"]["waiter_cmd"])
        self.assertIn("origin", err)

    def test_dispatch_without_origin_still_sends_and_warns_both_places(self):
        code, out, err = self.run_cli(self.DISPATCH)
        self.assertEqual(code, 0, err)
        first = self.first(out)
        self.assertTrue(first["fastpath"]["origin_missing"])
        self.assertTrue(first["fastpath"]["warnings"])
        self.assertIn("origin", err)

    def test_dispatch_unknown_ordinal_gives_no_command(self):
        code, out, err = self.run_cli(self.DISPATCH + ["--origin", "c"],
                                      pre_ordinal=None)
        first = self.first(out)
        self.assertIsNone(first["fastpath"]["waiter_cmd"])
        self.assertTrue(first["fastpath"]["warnings"])

    def test_pipeline_internal_dispatch_is_quiet(self):
        code, out, err = self.run_cli(
            self.DISPATCH + ["--delivery-mode", "pipeline_internal"])
        first = self.first(out)
        self.assertFalse(first["fastpath"]["required"])
        self.assertEqual(first["fastpath"]["warnings"], [])
        self.assertNotIn("WARN: fastpath", err)


def _spawn_fake_waiter(tid):
    """watch_wait と tid を cmdline に持つ生きたプロセス。fastpath_lease の
    生存判定（/proc/<pid>/cmdline）を満たすために使う。"""
    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)",
         "watch_wait", tid])


class WatchWaitTest(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp()
        self.env = dict(os.environ, HOME=self.state)
        self.sdir = os.path.join(self.state, "hooks", "state")
        os.makedirs(self.sdir)
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.kill()
            p.wait()

    def lease(self, tid, **kw):
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        proc = _spawn_fake_waiter(tid)
        self.procs.append(proc)
        time.sleep(0.2)
        data = {"pid": proc.pid, "thread_id": tid, "state": "waiting",
                "origin": "x", "started_at": now, "heartbeat_at": now}
        data.update(kw)
        with open(os.path.join(self.sdir, f"fast-wait-{tid}.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(data, fh)

    def run_wait(self, *args):
        return subprocess.run(
            [sys.executable, str(BRIDGES_DIR / "watch_wait.py"), *args],
            capture_output=True, text=True, env=self.env, timeout=30)

    def test_duplicate_foreground_for_same_dispatch_yields(self):
        self.lease("tid-d", after_ordinal=4)
        r = self.run_wait("--thread", "tid-d", "--after-ordinal", "4",
                          "--origin", "chat-9", "--max-wait", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FASTPATH_SKIPPED duplicate", r.stdout)

    def test_other_dispatch_of_same_thread_is_not_blocked(self):
        # 別派遣（after_ordinal が違う）の live waiter は重複と見なさない。
        # 見なすと次の派遣の waiter が黙って消え、第2層へ落ちる。
        self.lease("tid-e", after_ordinal=4)
        r = self.run_wait("--thread", "tid-e", "--after-ordinal", "7",
                          "--origin", "chat-9", "--max-wait", "1")
        self.assertNotIn("FASTPATH_SKIPPED duplicate", r.stdout)

    def test_legacy_lease_without_after_ordinal_is_not_blocking(self):
        self.lease("tid-f")
        r = self.run_wait("--thread", "tid-f", "--after-ordinal", "4",
                          "--origin", "chat-9", "--max-wait", "1")
        self.assertNotIn("FASTPATH_SKIPPED duplicate", r.stdout)

    def test_check_lease_ok_and_missing(self):
        self.lease("tid-g", after_ordinal=1)
        ok = self.run_wait("--thread", "tid-g", "--check-lease")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("LEASE_OK", ok.stdout)
        miss = self.run_wait("--thread", "tid-none", "--check-lease")
        self.assertEqual(miss.returncode, 3)
        self.assertIn("LEASE_MISSING", miss.stdout)

    def test_lease_records_after_ordinal(self):
        # poll は失敗させる（bridges.py が無い環境）。lease 書き込みだけを見る。
        self.run_wait("--thread", "tid-h", "--after-ordinal", "6",
                      "--origin", "chat-9", "--max-wait", "1")
        with open(os.path.join(self.sdir, "fast-wait-tid-h.json"),
                  encoding="utf-8") as fh:
            lease = json.load(fh)
        self.assertEqual(lease["after_ordinal"], 6)


class StatsTest(unittest.TestCase):
    def test_no_waiter_breakdown_by_origin_and_issue(self):
        from datetime import datetime, timedelta, timezone
        state = tempfile.mkdtemp()
        sdir = os.path.join(state, "hooks", "state")
        os.makedirs(sdir)
        reg = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()

        def entry(tid, origin):
            return {"thread_id": tid, "label": tid, "registered_at": reg,
                    "acked_at": reg, "origin": origin,
                    "delivery_mode": "user_waiting"}
        with open(os.path.join(sdir, "watch-ledger.json"), "w") as fh:
            json.dump({"entries": [entry("a", "main"), entry("b", "c1"),
                                   entry("c", "main")]}, fh)
        with open(os.path.join(sdir, "fastpath-issued.jsonl"), "w") as fh:
            fh.write(json.dumps({"ts": reg, "thread_id": "a",
                                 "origin_missing": True,
                                 "waiter_cmd_issued": False}) + "\n")
            fh.write(json.dumps({"ts": reg, "thread_id": "b",
                                 "origin_missing": False,
                                 "waiter_cmd_issued": True}) + "\n")
        r = subprocess.run(
            [sys.executable, str(BRIDGES_DIR / "fastpath_stats.py"),
             "--days", "2"], capture_output=True, text=True,
            env=dict(os.environ, HOME=state), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["no_waiter_count"], 3)
        self.assertEqual(out["no_waiter_by_origin"], {"main": 2, "c1": 1})
        self.assertEqual(out["no_waiter_cmd_issued_count"], 1)
        self.assertEqual(out["no_waiter_origin_missing_count"], 1)
        self.assertEqual(out["no_waiter_unrecorded_count"], 1)
        self.assertEqual(out["user_waiting_registered_count"], 3)
        kinds = {a["thread_id"]: a for a in out["anomalies"]
                 if a["kind"] == "no_waiter"}
        self.assertIs(kinds["b"]["cmd_issued"], True)
        self.assertIsNone(kinds["c"]["cmd_issued"])

    def test_since_option_narrows_window(self):
        from datetime import datetime, timedelta, timezone
        state = tempfile.mkdtemp()
        sdir = os.path.join(state, "hooks", "state")
        os.makedirs(sdir)
        old = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
        new = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        ents = [{"thread_id": "old", "label": "o", "registered_at": old,
                 "acked_at": old, "origin": "main",
                 "delivery_mode": "user_waiting"},
                {"thread_id": "new", "label": "n", "registered_at": new,
                 "acked_at": new, "origin": "main",
                 "delivery_mode": "user_waiting"}]
        with open(os.path.join(sdir, "watch-ledger.json"), "w") as fh:
            json.dump({"entries": ents}, fh)
        since = (datetime.now(timezone.utc)
                 - timedelta(hours=5)).isoformat()
        r = subprocess.run(
            [sys.executable, str(BRIDGES_DIR / "fastpath_stats.py"),
             "--days", "2", "--since", since],
            capture_output=True, text=True,
            env=dict(os.environ, HOME=state), timeout=30)
        out = json.loads(r.stdout)
        self.assertEqual(out["no_waiter_count"], 1)
        self.assertEqual(out["window_since"], since)


if __name__ == "__main__":
    unittest.main()
