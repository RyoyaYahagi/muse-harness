#!/usr/bin/env python3
"""bridges.py への t3check 統合（2000-01-01、トークン削減プログラム提案3）のテスト。

窓口が別ターンで実行していた送信前 brief 検査と送信後 sent／lengths 照合を
bridges.py の create／dispatch が内部で自動実行する統合の検証。対象は純関数と
ゲート関数のみ（ネットワークには触らない：post 照合は fetcher 注入で差し替える）。

- t3check.check_sent / check_lengths：CLI（cmd_sent / cmd_lengths）と
  bridges.py が共用する照合部品。
- bridges._run_brief_check / _t3check_brief_gate：create 送信前の検査。
  fail は SystemExit で送信前に止まること。
- bridges._t3check_brief_report：dispatch 用の報告のみ版。fail でも止まらない。
- bridges._t3check_post：送信後照合。失敗しても例外を投げず、結果 dict に
  ok=False と理由が残ること（送信済みの操作を例外で壊さない）。
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


t3check = _load("t3check", TOOLS / "bridges" / "t3check.py")
bridges = _load("bridges", TOOLS / "bridges" / "bridges.py")

PASS_BRIEF = """材料の所在： <host-root>/work/dev/material-x

## 本人の指示原文

テスト用の指示文面をそのまま置く。

## 目的

到達したい状態を書く。

## 制約

制約を書く。

## 完了条件

完了の条件を書く。
"""

FAIL_BRIEF = """ただの文章。見出しも宣言もない。
"""


def _write(text):
    fh = tempfile.NamedTemporaryFile(
        "w", suffix=".md", delete=False, encoding="utf-8")
    fh.write(text)
    fh.close()
    return fh.name


class CheckSentTest(unittest.TestCase):
    def test_contained(self):
        msgs = [{"role": "user", "text": "prefix " + PASS_BRIEF + " suffix"},
                {"role": "assistant", "text": "ok"}]
        r = t3check.check_sent(msgs, PASS_BRIEF)
        self.assertTrue(r["ok"])
        self.assertTrue(r["verbatim_contained"])
        self.assertEqual(r["user_messages"], 1)

    def test_missing(self):
        msgs = [{"role": "assistant", "text": "only assistant"}]
        r = t3check.check_sent(msgs, PASS_BRIEF)
        self.assertFalse(r["ok"])
        self.assertEqual(r["user_messages"], 0)

    def test_assistant_text_does_not_count(self):
        msgs = [{"role": "assistant", "text": PASS_BRIEF}]
        r = t3check.check_sent(msgs, PASS_BRIEF)
        self.assertFalse(r["ok"])


class CheckLengthsTest(unittest.TestCase):
    def test_normal(self):
        msgs = [{"role": "user", "text": "abc"},
                {"role": "assistant", "text": "de"}]
        r = t3check.check_lengths(msgs)
        self.assertTrue(r["ok"])
        self.assertEqual(r["max_chars"], 3)
        self.assertFalse(r["truncation_suspect"])

    def test_truncation_suspect(self):
        msgs = [{"role": "user", "text": "x" * (t3check.CAP - 400)}]
        r = t3check.check_lengths(msgs)
        self.assertFalse(r["ok"])
        self.assertTrue(r["truncation_suspect"])


class BriefGateTest(unittest.TestCase):
    def test_run_brief_check_pass(self):
        rc, out = bridges._run_brief_check(
            _write(PASS_BRIEF), "<provider-a>-<light-model>")
        self.assertEqual(rc, 0, out)

    def test_run_brief_check_fail(self):
        rc, out = bridges._run_brief_check(
            _write(FAIL_BRIEF), "<provider-a>-<light-model>")
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL:", out)

    def test_gate_passes_and_reports(self):
        r = bridges._t3check_brief_gate(
            _write(PASS_BRIEF), "<provider-a>-<light-model>")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fails"], 0)

    def test_gate_stops_on_fail(self):
        with self.assertRaises(SystemExit):
            bridges._t3check_brief_gate(
                _write(FAIL_BRIEF), "<provider-a>-<light-model>")

    def test_report_never_stops(self):
        r = bridges._t3check_brief_report(
            _write(FAIL_BRIEF), "<provider-a>-<light-model>")
        self.assertFalse(r["ok"])
        self.assertGreaterEqual(r["fails"], 1)


class PostCheckTest(unittest.TestCase):
    def test_post_ok(self):
        msgs = [{"role": "user", "text": PASS_BRIEF},
                {"role": "assistant", "text": "done"}]
        r = bridges._t3check_post("tid-x", PASS_BRIEF,
                                   fetcher=lambda tid: msgs)
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["sent"]["ok"])
        self.assertTrue(r["lengths"]["ok"])

    def test_post_sent_mismatch(self):
        msgs = [{"role": "user", "text": "different text"}]
        r = bridges._t3check_post("tid-x", PASS_BRIEF,
                                   fetcher=lambda tid: msgs)
        self.assertFalse(r["ok"])
        self.assertFalse(r["sent"]["ok"])

    def test_post_fetch_error_is_recorded_not_raised(self):
        def boom(tid):
            raise RuntimeError("bridge down")
        r = bridges._t3check_post("tid-x", PASS_BRIEF, fetcher=boom)
        self.assertFalse(r["ok"])
        self.assertIn("error", r)


class CliIntegrationTest(unittest.TestCase):
    """create／dispatch の CLI 経路（ネットワークは mock）で、統合が
    実際に効くことを見る：検査 fail の create は何も送らずに止まり、
    成功時は出力 JSON に t3check が埋め込まれる。"""

    def run_cli(self, argv, brief, message_transform=None, err_buf=None,
                runs_latest=None, runs_stopvalve=None):
        import contextlib
        import io
        import json as _json
        import sys
        from unittest import mock
        path = _write(brief)
        argv = [a.replace("@F", path) for a in argv]
        sent = {}

        def fake_call(svc, p, body=None, timeout=None):
            if p == "/thread/create":
                sent["text"] = body["text"]
                return {"ok": True, "thread_id": "t-1",
                        "effort_verified": True}
            if p.endswith("/messages"):
                text = sent.get("text", "")
                if message_transform is not None:
                    text = message_transform(text)
                return {"messages": [
                    {"role": "user", "text": text}]}
            if p.endswith("/runs"):
                out = {"latest": runs_latest or {
                    "provider": "<provider-a>Agent", "ordinal": 1,
                    "status": "completed"}}
                if runs_stopvalve is not None:
                    out["stopvalve"] = runs_stopvalve
                return out
            if p.endswith("/dispatch"):
                sent["text"] = body["text"]
                sent["body"] = body
                return {"ok": True}
            return {"ok": True}

        out_buf = io.StringIO()
        code = 0
        with mock.patch.object(sys, "argv", ["bridges.py"] + argv), \
             mock.patch.object(bridges, "call", fake_call), \
             mock.patch.object(bridges, "_journal", lambda rec: None), \
             mock.patch.object(bridges, "_circuit_gate",
                               lambda *a, **k: None), \
             mock.patch.object(bridges, "_auto_watch",
                               lambda *a, **k: None), \
             contextlib.redirect_stdout(out_buf), \
             contextlib.redirect_stderr(err_buf or io.StringIO()):
            try:
                bridges.main()
            except SystemExit as e:
                code = e.code if e.code is not None else 0
        return code, out_buf.getvalue(), sent

    CREATE = ["t3", "create", "--file", "@F", "--project",
              "00000000-0000-4000-8000-000000000005", "--title", "t",
              "--instance", "<provider-a>Agent", "--model",
              "<provider-a>-<light-model>", "--task", "design",
              "--budget-profile", "exec-standard"]

    def test_create_bad_brief_sends_nothing(self):
        code, out, sent = self.run_cli(self.CREATE, FAIL_BRIEF)
        self.assertIsInstance(code, str)
        self.assertIn("t3check brief failed", code)
        self.assertNotIn("text", sent)

    @staticmethod
    def _first_json(out):
        import json as _json
        return _json.JSONDecoder().raw_decode(out.strip())[0]

    def test_create_good_brief_embeds_t3check(self):
        code, out, sent = self.run_cli(self.CREATE, PASS_BRIEF)
        self.assertEqual(code, 0, out)
        first = self._first_json(out)
        self.assertTrue(first["t3check"]["brief"]["ok"])
        self.assertTrue(first["t3check"]["post"]["ok"])

    def test_create_skip_flag_bypasses_gate(self):
        code, out, sent = self.run_cli(
            self.CREATE + ["--skip-t3check"], FAIL_BRIEF)
        self.assertEqual(code, 0, out)
        first = self._first_json(out)
        self.assertEqual(first["t3check"]["skipped"], "--skip-t3check")
        self.assertIn("text", sent)

    def test_dispatch_embeds_t3check(self):
        argv = ["t3", "dispatch", "tid-1", "--file", "@F",
                "--kind", "continuation"]
        code, out, sent = self.run_cli(argv, PASS_BRIEF)
        self.assertEqual(code, 0, out)
        first = self._first_json(out)
        self.assertTrue(first["t3check"]["post"]["ok"])
        self.assertTrue(first["t3check"]["brief_report"]["ok"])


class FailedContinuationBlockTest(unittest.TestCase):
    """失敗・停止直後 run への継続 dispatch 既定ブロック（2000-01-01）。"""

    DISPATCH = ["t3", "dispatch", "tid-1", "--file", "@F",
                "--kind", "continuation"]
    SV_STOPPED = {"exit_reason": "soft_stopped_verify",
                  "trigger_metric": {"metric": "verify_fail_streak",
                                     "value": 2, "limit": 2},
                  "handoff": "15行ハンドオフ"}

    def run_dispatch(self, argv=None, latest=None, sv=None):
        return CliIntegrationTest().run_cli(
            argv or self.DISPATCH, PASS_BRIEF,
            runs_latest=latest, runs_stopvalve=sv)

    def test_failed_run_blocked_nothing_sent(self):
        code, out, sent = self.run_dispatch(
            latest={"provider": "<provider-a>Agent", "ordinal": 3,
                    "status": "failed"},
            sv=self.SV_STOPPED)
        self.assertEqual(code, 1, out)
        first = CliIntegrationTest._first_json(out)
        self.assertFalse(first["sent"])
        self.assertEqual(first["code"], "failed_continuation_blocked")
        self.assertIn("FAILURE_HANDOFF", first["fix_hint"])
        self.assertNotIn("text", sent)

    def test_completed_but_stopped_blocked(self):
        code, out, sent = self.run_dispatch(
            latest={"provider": "<provider-a>Agent", "ordinal": 3,
                    "status": "completed"},
            sv=self.SV_STOPPED)
        self.assertEqual(code, 1, out)
        self.assertNotIn("text", sent)

    def test_override_sends_with_flag(self):
        code, out, sent = self.run_dispatch(
            argv=self.DISPATCH + ["--allow-failed-continuation"],
            latest={"provider": "<provider-a>Agent", "ordinal": 3,
                    "status": "interrupted"},
            sv=self.SV_STOPPED)
        self.assertEqual(code, 0, out)
        self.assertTrue(sent["body"]["allow_failed_continuation"])

    def test_completed_normal_not_blocked(self):
        code, out, sent = self.run_dispatch(
            latest={"provider": "<provider-a>Agent", "ordinal": 3,
                    "status": "completed"})
        self.assertEqual(code, 0, out)
        self.assertIn("text", sent)
        self.assertNotIn("allow_failed_continuation", sent["body"])

    def test_running_steering_not_blocked(self):
        code, out, sent = self.run_dispatch(
            latest={"provider": "<provider-a>Agent", "ordinal": 3,
                    "status": "running"},
            sv=self.SV_STOPPED)
        self.assertEqual(code, 0, out)
        self.assertIn("text", sent)

    def test_no_stopvalve_summary_not_blocked_client_side(self):
        # consult 等 stopvalve 未登録スレッドはクライアントでは止めない
        # （サーバー側が非 consult を背後で止める）。
        code, out, sent = self.run_dispatch(
            latest={"provider": "<provider-a>Agent", "ordinal": 3,
                    "status": "failed"})
        self.assertEqual(code, 0, out)
        self.assertIn("text", sent)


class PipeFix20000101Test(unittest.TestCase):
    """配管修理3点（2000-01-01）：WARN本文破棄／注入前ファイル検査／
    check_sent と strip_worker_prompt の衝突。"""

    def test_gate_keeps_warning_bodies_and_emits_stderr(self):
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            r = bridges._t3check_brief_gate(
                _write(PASS_BRIEF), "<provider-a>-<light-model>")
        self.assertTrue(r["ok"])
        self.assertGreaterEqual(r["warns"], 1)
        self.assertEqual(len(r["warnings"]), r["warns"])
        for w in r["warnings"]:
            self.assertIn(w, err.getvalue())

    def test_report_keeps_warning_bodies(self):
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            r = bridges._t3check_brief_report(
                _write(PASS_BRIEF), None)
        self.assertTrue(r["ok"])
        self.assertTrue(r["warnings"])
        self.assertIn(r["warnings"][0], err.getvalue())

    def test_gate_inspects_injected_text_not_file(self):
        # ファイルは監査型で audit warn が出るが、CLI 注入後の
        # audit（XL）宣言込み本文では出ない。逆に XL の
        # チェックポイント漏れ warn は注入後で初めて出る。
        audit_brief = PASS_BRIEF.replace(
            "到達したい状態を書く。", "全ファイル精読の監査を行う。")
        path = _write(audit_brief)
        plain = bridges._t3check_brief_gate(path, "<provider-a>-<light-model>")
        self.assertTrue(any("audit" in w for w in plain["warnings"]),
                        plain)
        injected = "budget_profile: audit\nbudget_reason: 精読\n\n" \
            + audit_brief
        r = bridges._t3check_brief_gate(
            path, "<provider-a>-<light-model>", text=injected)
        self.assertFalse(any("audit（XL）宣言がない" in w
                             for w in r["warnings"]), r)
        self.assertTrue(any("チェックポイント" in w
                            for w in r["warnings"]), r)

    def test_gate_wallclock_injection_covers_long_wait(self):
        wait_brief = PASS_BRIEF.replace(
            "到達したい状態を書く。", "CI終端を待ってから報告する。")
        path = _write(wait_brief)
        plain = bridges._t3check_brief_gate(path, "<provider-a>-<light-model>")
        self.assertTrue(any("wallclock: heavy" in w
                            for w in plain["warnings"]), plain)
        injected = "budget_profile: L\nwallclock: heavy\n\n" + wait_brief
        r = bridges._t3check_brief_gate(
            path, "<provider-a>-<light-model>", text=injected)
        self.assertFalse(any("長時間の待ち" in w
                             for w in r["warnings"]), r)

    def test_check_sent_accepts_stripped_worker_body(self):
        sent = ("budget_profile: L\nwallclock: heavy\n\n" + PASS_BRIEF)
        delivered = "SCAFFOLD\n---\n" + t3check.strip_worker_prompt(sent)
        r = t3check.check_sent(
            [{"role": "user", "text": delivered}], sent)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["matched_form"], "stripped")

    def test_check_sent_accepts_frontmatter_stripped(self):
        sent = ("---\nbudget_profile: L\ntitle: x\n---\n" + PASS_BRIEF)
        delivered = t3check.strip_worker_prompt(sent)
        r = t3check.check_sent(
            [{"role": "user", "text": delivered}], sent)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["matched_form"], "stripped")

    def test_check_sent_still_fails_on_truncation(self):
        sent = "budget_profile: L\n\n" + PASS_BRIEF
        delivered = t3check.strip_worker_prompt(sent)[:40]
        r = t3check.check_sent(
            [{"role": "user", "text": delivered}], sent)
        self.assertFalse(r["ok"], r)
        self.assertIsNone(r["matched_form"])

    def test_strip_mirror_keeps_body_after_heading(self):
        # ## 見出し以降の宣言風の行は本文として残る（ホスト側と同じ）。
        text = "budget_profile: L\n\n## 目的\nbudget_profile: S\n"
        self.assertEqual(t3check.strip_worker_prompt(text),
                         "## 目的\nbudget_profile: S\n")


class CliPipeFixTest(CliIntegrationTest):
    def test_create_post_check_passes_on_stripped_delivery(self):
        # ホストは宣言行を除去して送る。post 照合が常時 FAIL に
        # ならないこと（修理前は verbatim_contained=False）。
        code, out, sent = self.run_cli(
            self.CREATE, PASS_BRIEF,
            message_transform=lambda t:
                "SCAFFOLD\n" + t3check.strip_worker_prompt(t))
        self.assertEqual(code, 0, out)
        first = self._first_json(out)
        self.assertIn("budget_profile", sent["text"])
        self.assertTrue(first["t3check"]["post"]["ok"], first)
        self.assertEqual(
            first["t3check"]["post"]["sent"]["matched_form"],
            "stripped")
        # WARN 本文が create 出力 JSON にも残る。
        self.assertTrue(first["t3check"]["brief"]["warnings"], first)

    def test_create_cli_wallclock_suppresses_wait_warn(self):
        wait_brief = PASS_BRIEF.replace(
            "到達したい状態を書く。", "CI終端を待ってから報告する。")
        code, out, sent = self.run_cli(
            self.CREATE + ["--wallclock", "heavy"], wait_brief)
        self.assertEqual(code, 0, out)
        first = self._first_json(out)
        warns = first["t3check"]["brief"]["warnings"]
        self.assertFalse(any("長時間の待ち" in w for w in warns),
                         warns)


if __name__ == "__main__":
    unittest.main()
