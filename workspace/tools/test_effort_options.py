"""Tests for the <provider-a>Agent model rules in _effort_options.

BRIDGES_PATH selects the implementation under test (default: the
staged bridges/bridges.py next to this file), so the same tests can be
run against the original to confirm they fail first.
"""
import importlib.util, os, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get("BRIDGES_PATH",
                      os.path.join(HERE, "bridges", "bridges.py"))
_spec = importlib.util.spec_from_file_location("bridges_under_test", PATH)
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

LIGHT_MODEL = "<provider-a>-<light-model>"
STRONG_MODEL = "<provider-a>-<strong-model>"
MID_MODEL = "<provider-a>-<mid-model>"


def opts(model, effort, instance="<provider-a>Agent"):
    return B._effort_options(instance, model, effort)


class ProviderAAgentEffortTest(unittest.TestCase):
    def assert_both_ids(self, result, effort):
        self.assertEqual(result, [{"id": "effort", "value": effort},
                                  {"id": "reasoningEffort", "value": effort}])

    def test_light_model_xhigh_allowed(self):
        self.assert_both_ids(opts(LIGHT_MODEL, "xhigh"), "xhigh")

    def test_strong_model_xhigh_allowed(self):
        self.assert_both_ids(opts(STRONG_MODEL, "xhigh"), "xhigh")

    def test_mid_model_xhigh_rejected_with_allowed_models_named(self):
        with self.assertRaises(SystemExit) as cm:
            opts(MID_MODEL, "xhigh")
        msg = str(cm.exception)
        self.assertIn("xhigh", msg)
        self.assertIn("<light-model>", msg)
        self.assertIn("<strong-model>", msg)

    def test_strong_model_max_allowed(self):
        self.assert_both_ids(opts(STRONG_MODEL, "max"), "max")

    def test_mid_model_max_rejected(self):
        with self.assertRaises(SystemExit) as cm:
            opts(MID_MODEL, "max")
        self.assertIn("max is <strong-model>-only", str(cm.exception))

    def test_light_model_max_still_rejected(self):
        with self.assertRaises(SystemExit):
            opts(LIGHT_MODEL, "max")

    def test_mid_model_high_unaffected(self):
        self.assert_both_ids(opts(MID_MODEL, "high"), "high")

    def test_none_model_xhigh_rejected(self):
        with self.assertRaises(SystemExit):
            opts(None, "xhigh")

    def test_task_mapping_never_derives_xhigh(self):
        self.assertNotIn("xhigh", B.TASK_EFFORT.values())

    def test_apply_effort_uses_same_validation(self):
        # `t3 effort` goes through _apply_effort -> _effort_options, so
        # the rule must hold there without a second validator.
        with mock.patch.object(B, "call") as call:
            with self.assertRaises(SystemExit):
                B._apply_effort("t1", "<provider-a>Agent", MID_MODEL, "xhigh")
            call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
