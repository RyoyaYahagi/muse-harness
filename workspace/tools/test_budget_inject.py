"""Tests for the --budget-profile / --budget-reason body injection.

BRIDGES_PATH selects the implementation under test (default: the
modified bridges.py next to this file), so the same tests can be run
against the original to confirm they fail first.
"""
import contextlib, importlib.util, io, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get("BRIDGES_PATH", os.path.join(HERE, "bridges", "bridges.py"))
_spec = importlib.util.spec_from_file_location("bridges_under_test", PATH)
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)


def inj(text, profile, reason=None):
    return B._inject_budget_declaration(text, profile, reason)


FM = "---\nbudget_profile: S\ntask_type: impl\n---\n\n# T\n\n## 目的\nx\n"
BARE = "# T\n\nbody\n\n## 目的\nx\n"
COMMENT = "<!-- note -->\n# T\n\nbody\n\n## 目的\nx\n"
FM_NO_DECL = "---\ntask_type: impl\n---\n\n# T\n\n## 目的\nx\n"


class InjectTest(unittest.TestCase):
    def test_unset_flag_leaves_body(self):
        for t in (FM, BARE, COMMENT):
            self.assertEqual(inj(t, None), t)

    def test_frontmatter_gets_line_inside(self):
        out = inj(FM_NO_DECL, "M")
        self.assertEqual(out, FM_NO_DECL.replace(
            "---\ntask_type", "---\nbudget_profile: M\ntask_type", 1))

    def test_bare_form_gets_line_on_top(self):
        out = inj(BARE, "L")
        self.assertTrue(out.startswith("budget_profile: L\n\n# T"))
        self.assertTrue(out.endswith(BARE))

    def test_comment_prefixed_form(self):
        out = inj(COMMENT, "M")
        self.assertTrue(out.startswith("budget_profile: M\n\n<!-- note -->"))

    def test_same_value_unchanged(self):
        self.assertEqual(inj(FM, "S"), FM)
        self.assertEqual(inj("budget_profile: M\n" + BARE, "M"),
                         "budget_profile: M\n" + BARE)

    def test_different_value_raises(self):
        with self.assertRaises(ValueError):
            inj(FM, "M")
        with self.assertRaises(ValueError):
            inj("budget_profile: L\n" + BARE, "M")

    def test_declaration_below_first_h2_is_prose(self):
        t = "# T\n\n## 例\nbudget_profile: L\n"
        out = inj(t, "M")
        self.assertTrue(out.startswith("budget_profile: M\n"))

    def test_open_frontmatter_is_not_frontmatter(self):
        # unclosed "---": a plain rule, so the bare form applies
        t = "---\nbudget text\n\n## h\n"
        self.assertTrue(inj(t, "S").startswith("budget_profile: S\n\n---"))
        # closed but with a prose line: not frontmatter either
        t = "---\nthis is prose\n---\n\n## h\n"
        self.assertTrue(inj(t, "S").startswith("budget_profile: S\n\n---"))

    def test_xl_without_reason_raises(self):
        for t in (FM_NO_DECL, BARE):
            with self.assertRaises(ValueError):
                inj(t, "XL")

    def test_xl_with_reason_inserts_both(self):
        out = inj(FM_NO_DECL, "XL", "探索上限で止まったため")
        self.assertIn("budget_profile: XL\nbudget_reason: 探索上限で止まったため\n"
                      "task_type: impl", out)
        out = inj(BARE, "XL", "理由")
        self.assertTrue(out.startswith(
            "budget_profile: XL\nbudget_reason: 理由\n\n# T"))

    def test_xl_existing_reason_in_body_counts(self):
        t = "---\nbudget_profile: XL\nbudget_reason: r\n---\n## h\n"
        self.assertEqual(inj(t, "XL"), t)
        t2 = "---\nbudget_reason: r\n---\n## h\n"
        self.assertIn("budget_profile: XL", inj(t2, "XL"))

    def test_xl_declared_without_reason_adds_reason_only(self):
        t = "---\nbudget_profile: XL\n---\n## h\n"
        self.assertEqual(
            inj(t, "XL", "r"),
            "---\nbudget_profile: XL\nbudget_reason: r\n---\n## h\n")

    def test_conflicting_reason_raises(self):
        t = "---\nbudget_profile: XL\nbudget_reason: a\n---\n## h\n"
        with self.assertRaises(ValueError):
            inj(t, "XL", "b")

    def test_reason_with_non_xl_or_multiline_raises(self):
        with self.assertRaises(ValueError):
            inj(BARE, "M", "r")
        with self.assertRaises(ValueError):
            inj(BARE, "XL", "a\nb")
        with self.assertRaises(ValueError):
            inj(BARE, "XL", "  ")

    def test_reason_with_colon_is_quoted(self):
        out = inj(BARE, "XL", "a: b")
        self.assertIn('budget_reason: "a: b"', out)


class WallclockTest(unittest.TestCase):
    def test_heavy_injected_on_top(self):
        out = B._inject_wallclock_declaration(BARE, "heavy")
        self.assertTrue(out.startswith("wallclock: heavy\n\n# T"))

    def test_heavy_inside_frontmatter(self):
        out = B._inject_wallclock_declaration(FM_NO_DECL, "heavy")
        self.assertIn("---\nwallclock: heavy\ntask_type", out)

    def test_existing_heavy_unchanged(self):
        t = "wallclock: heavy\n\n" + BARE
        self.assertEqual(B._inject_wallclock_declaration(t, "heavy"), t)

    def test_conflicting_value_stops(self):
        with self.assertRaises(SystemExit):
            B._inject_wallclock_declaration(
                "wallclock: standard\n\n" + BARE, "heavy")

    def test_unknown_value_stops(self):
        with self.assertRaises(SystemExit):
            B._inject_wallclock_declaration(BARE, "light")

    def test_none_unchanged(self):
        self.assertEqual(B._inject_wallclock_declaration(BARE, None), BARE)


class CliTest(unittest.TestCase):
    """Argument handling and the send-side wiring of create/dispatch."""

    # 既定ブリーフは t3check の機械検査を通る形にする（2000-01-01の
    # bridges.py 統合で create 送信前に brief 検査が自動実行されるため。
    # このテストの主題は予算宣言の注入で、ブリーフ本文は付随物）。
    def run_cli(self, argv, brief="材料の所在： <host-root>/work/dev/m\n\n# T\n\n"
                                  "## 本人の指示原文\n\nテスト用の指示文面。\n\n"
                                  "## 目的\nx\n\n## 制約\nx\n\n"
                                  "## 完了条件\nx\n"):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "brief.md")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(brief)
        argv = [a.replace("@F", f) for a in argv]
        sent, journal = [], []
        def fake_call(svc, path, body=None, timeout=None):
            sent.append((path, body))
            if path.endswith("/runs"):
                return {"latest": {"provider": "<provider-a>Agent", "ordinal": 1}}
            return {"ok": True, "thread_id": "t-1"}
        err = io.StringIO()
        code = 0
        with mock.patch.object(sys, "argv", ["bridges.py"] + argv), \
             mock.patch.object(B, "call", fake_call), \
             mock.patch.object(B, "_journal", journal.append), \
             mock.patch.object(B, "_circuit_gate", lambda *a, **k: None), \
             mock.patch.object(B, "_auto_watch", lambda *a, **k: None), \
             mock.patch.object(B, "_apply_effort", lambda *a, **k: None), \
             mock.patch.object(B, "_warn_if_stale_continuation",
                               lambda *a, **k: None), \
             contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(err):
            try:
                B.main()
            except SystemExit as e:
                code = e.code if e.code is not None else 0
        with open(f, encoding="utf-8") as fh:
            after = fh.read()
        return code, sent, journal, after, brief

    CREATE = ["t3", "create", "--file", "@F", "--project", "p",
              "--title", "t", "--instance", "<provider-a>Agent",
              "--model", "<provider-a>-<mid-model>", "--task", "design"]
    DISPATCH = ["t3", "dispatch", "tid-1", "--file", "@F",
                "--kind", "continuation"]

    def test_reason_alone_is_cli_error(self):
        for base in (self.CREATE, self.DISPATCH):
            code, sent, journal, _, _ = self.run_cli(
                base + ["--budget-reason", "r"])
            self.assertIsInstance(code, str)
            self.assertIn("--budget-reason requires --budget-profile", code)
            self.assertEqual(
                [s for s in sent if not s[0].endswith("/runs")], [])
            self.assertEqual(journal, [])

    def test_xl_without_reason_sends_and_journals_nothing(self):
        for base in (self.CREATE, self.DISPATCH):
            code, sent, journal, _, _ = self.run_cli(
                base + ["--budget-profile", "XL"])
            self.assertIsInstance(code, str)
            self.assertIn("budget", code)
            self.assertEqual(
                [s for s in sent if not s[0].endswith("/runs")], [])
            self.assertEqual(journal, [])

    def test_text_is_injected_and_file_untouched(self):
        for base, path in ((self.CREATE, "/thread/create"),
                           (self.DISPATCH, "/thread/tid-1/dispatch")):
            code, sent, journal, after, brief = self.run_cli(
                base + ["--budget-profile", "XL", "--budget-reason", "r"])
            self.assertEqual(code, 0)
            bodies = [b for p, b in sent if p == path]
            self.assertEqual(len(bodies), 1)
            self.assertTrue(bodies[0]["text"].startswith(
                "budget_profile: XL\nbudget_reason: r\n"))
            self.assertEqual(after, brief)

    def test_no_flag_dispatch_sends_body_unchanged(self):
        code, sent, _, _, brief = self.run_cli(self.DISPATCH)
        self.assertEqual(code, 0)
        self.assertEqual(
            [b for p, b in sent if p == "/thread/tid-1/dispatch"][0]["text"],
            brief)

    def test_undeclared_create_stops_before_send(self):
        # 未宣言 create は S フォールバックで途中停止しやすいため送信前停止
        code, sent, journal, _, _ = self.run_cli(self.CREATE)
        self.assertIsInstance(code, str)
        self.assertIn("budget profile", code)
        self.assertEqual(
            [s for s in sent if not s[0].endswith("/runs")], [])
        self.assertEqual(journal, [])

    def test_body_declared_create_ok_and_journals_profile(self):
        code, sent, journal, _, _ = self.run_cli(
            self.CREATE,
            brief="budget_profile: exec-standard\n"
                  "材料の所在： <host-root>/work/dev/m\n\n# T\n\n"
                  "## 本人の指示原文\n\nテスト用の指示文面。\n\n"
                  "## 目的\nx\n\n## 制約\nx\n\n## 完了条件\nx\n")
        self.assertEqual(code, 0)
        intents = [j for j in journal if j.get("kind") == "intent"]
        self.assertEqual(intents[0]["budget_profile"], "L")

    def test_mismatch_with_body_stops_before_send(self):
        brief = "---\nbudget_profile: S\n---\n## h\n"
        for base in (self.CREATE, self.DISPATCH):
            code, sent, journal, _, _ = self.run_cli(
                base + ["--budget-profile", "M"], brief=brief)
            self.assertIsInstance(code, str)
            self.assertIn("budget", code)
            self.assertEqual(
                [s for s in sent if not s[0].endswith("/runs")], [])
            self.assertEqual(journal, [])




class ThreeBandTest(unittest.TestCase):
    """3帯入口（2000-01-01相談）: recon/exec-standard/exec-heavy を
    受け付け、宣言注入・ジャーナルでは現行名へ写像する。"""

    def test_flag_aliases_map_to_canonical(self):
        for alias, canon in (("recon", "<light-model>-recon"),
                             ("exec-standard", "L"),
                             ("exec-heavy", "XL")):
            self.assertEqual(
                B._budget_profile_of(["--budget-profile", alias]), canon)
        for legacy in ("<light-model>-recon", "S", "M", "L", "XL"):
            self.assertEqual(
                B._budget_profile_of(["--budget-profile", legacy]), legacy)

    def test_alias_injection_writes_canonical(self):
        self.assertTrue(inj(BARE, "recon").startswith(
            "budget_profile: <light-model>-recon\n"))
        self.assertTrue(inj(BARE, "exec-standard").startswith(
            "budget_profile: L\n"))
        self.assertTrue(inj(BARE, "exec-heavy", "r").startswith(
            "budget_profile: XL\nbudget_reason: r\n"))

    def test_exec_heavy_needs_reason_like_xl(self):
        with self.assertRaises(ValueError):
            inj(BARE, "exec-heavy")
        with self.assertRaises(ValueError):
            inj(BARE, "exec-standard", "r")

    def test_body_alias_agrees_and_is_rewritten(self):
        # 本文3帯宣言 × フラグ現行名／3帯名のどちらでも矛盾にせず、
        # 停止弁が読める現行名へ書き換えて送る
        t = "budget_profile: exec-standard\n" + BARE
        self.assertEqual(inj(t, "L"), "budget_profile: L\n" + BARE)
        self.assertEqual(inj(t, "exec-standard"),
                         "budget_profile: L\n" + BARE)
        t = "---\nbudget_profile: recon\n---\n## h\n"
        self.assertEqual(inj(t, "<light-model>-recon"),
                         "---\nbudget_profile: <light-model>-recon\n---\n## h\n")

    def test_body_alias_contradiction_raises(self):
        with self.assertRaises(ValueError):
            inj("budget_profile: recon\n" + BARE, "exec-standard")
        with self.assertRaises(ValueError):
            inj("budget_profile: exec-standard\n" + BARE, "M")

    def test_no_flag_body_alias_normalized(self):
        t = "budget_profile: exec-standard\n" + BARE
        self.assertEqual(inj(t, None), "budget_profile: L\n" + BARE)
        # 最初の ## より下は散文なので触らない
        t = "# T\n\n## 例\nbudget_profile: exec-standard\n"
        self.assertEqual(inj(t, None), t)

    def test_no_flag_exec_heavy_needs_reason(self):
        with self.assertRaises(ValueError):
            inj("budget_profile: exec-heavy\n" + BARE, None)
        t = "budget_profile: exec-heavy\nbudget_reason: r\n" + BARE
        self.assertEqual(
            inj(t, None),
            "budget_profile: XL\nbudget_reason: r\n" + BARE)

    def test_cli_exec_standard_journals_canonical(self):
        code, sent, journal, _, _ = CliTest().run_cli(
            CliTest.CREATE + ["--budget-profile", "exec-standard"])
        self.assertEqual(code, 0)
        bodies = [b for p, b in sent if p == "/thread/create"]
        self.assertTrue(bodies[0]["text"].startswith(
            "budget_profile: L\n"))
        intents = [j for j in journal if j.get("kind") == "intent"]
        self.assertEqual(intents[0]["budget_profile"], "L")

    def test_cli_exec_heavy_without_reason_sends_nothing(self):
        code, sent, journal, _, _ = CliTest().run_cli(
            CliTest.CREATE + ["--budget-profile", "exec-heavy"])
        self.assertIsInstance(code, str)
        self.assertIn("budget", code)
        self.assertEqual(
            [s for s in sent if not s[0].endswith("/runs")], [])
        self.assertEqual(journal, [])

class AuditAndContinuationTest(unittest.TestCase):
    """監査型 audit alias と継続文脈肥大 warn（2000-01-01）。"""

    def test_audit_alias_maps_to_xl_and_needs_reason(self):
        self.assertEqual(B._canonical_budget_profile("audit"), "XL")
        with self.assertRaises(ValueError):
            inj(BARE, "audit")
        out = inj(BARE, "audit", "全ファイル精読の監査")
        self.assertTrue(out.startswith("budget_profile: XL\n"))

    def test_body_audit_declaration_normalized(self):
        t = "budget_profile: audit\nbudget_reason: r\n" + BARE
        self.assertEqual(
            inj(t, None),
            "budget_profile: XL\nbudget_reason: r\n" + BARE)
        with self.assertRaises(ValueError):
            inj("budget_profile: audit\n" + BARE, None)

    def test_continuation_context_warning_threshold(self):
        self.assertIsNone(B._continuation_context_warning(None))
        self.assertIsNone(B._continuation_context_warning(0))
        self.assertIsNone(B._continuation_context_warning(3))
        w = B._continuation_context_warning(4)
        self.assertIn("input_tokens", w)
        self.assertIn("新規スレッド", w)
        self.assertIsNotNone(B._continuation_context_warning(9))


if __name__ == "__main__":
    unittest.main()
