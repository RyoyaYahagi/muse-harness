#!/usr/bin/env python3
"""bridges.py の consult プロジェクトガード（_guard_consult_project）のテスト。

2000-01-01：トークン削減の相談が worker モードのまま scratch プロジェクトへ
作られた事故を受けた機械ガード。種別×プロジェクトの対応が食い違う create を
送信前に止めることが役割。bridges.py をモジュールとして読み、純関数の
ガードだけを叩く（ネットワークには触らない）。
"""
import importlib.util
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "bridges", str(TOOLS / "bridges" / "bridges.py"))
bridges = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridges)

CONSULT = bridges.CONSULT_PROJECT_ID
DEV = "00000000-0000-4000-8000-000000000005"
SCRATCH = "00000000-0000-4000-8000-000000000006"


class ConsultProjectGuardTest(unittest.TestCase):
    def guard(self, kind, mode, project):
        return bridges._guard_consult_project(kind, mode, project)

    def test_opinion_worker_scratch_fails(self):
        # 2000-01-01 の事故そのもの：種別は opinion なのに worker/scratch
        with self.assertRaises(SystemExit):
            self.guard("opinion", "worker", SCRATCH)

    def test_opinion_consult_consult_project_ok(self):
        self.assertIsNone(self.guard("opinion", "consult", CONSULT))

    def test_opinion_consult_wrong_project_fails(self):
        with self.assertRaises(SystemExit):
            self.guard("opinion", "consult", SCRATCH)

    def test_consultation_worker_dev_fails(self):
        with self.assertRaises(SystemExit):
            self.guard("consultation", "worker", DEV)

    def test_consult_mode_wrong_project_fails(self):
        with self.assertRaises(SystemExit):
            self.guard(None, "consult", DEV)

    def test_worker_on_consult_project_fails(self):
        with self.assertRaises(SystemExit):
            self.guard("implementation", "worker", CONSULT)

    def test_implementation_worker_dev_ok(self):
        self.assertIsNone(self.guard("implementation", "worker", DEV))

    def test_design_worker_dev_ok(self):
        # 設計は現行では worker レーン（consult 移行は Stage 3 以降で未実施）
        self.assertIsNone(self.guard("design", "worker", DEV))

    def test_no_task_consult_ok(self):
        self.assertIsNone(self.guard(None, "consult", CONSULT))


if __name__ == "__main__":
    unittest.main()
