#!/usr/bin/env python3
"""fast_gate.py の境界の契約テスト（unittest、標準ライブラリのみ）。

一時ツリーを組んで本物のゲートを子プロセスで走らせ、外から見える振る舞い
（終了コード・先頭行・所要時間・ツリー不変）だけを確かめる。

red-first の確認では FAST_GATE_UNDER_TEST に壊した実装のパスを渡す。
実行: python3 -m unittest test_fast_gate （tools/ ディレクトリで）
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = Path(os.environ.get("FAST_GATE_UNDER_TEST") or HERE / "fast_gate.py")

MANIFEST = {
    "tests": {
        "test_a.py": {"tier": "fast", "deps": ["a.py"]},
        "test_c.py": {"tier": "fast", "deps": []},
        "test_heavy.py": {"tier": "full", "deps": []},
    },
    "not_tests": {},
    "import_smoke_skip": {},
}

FILES = {
    "a.py": "def add(x, y):\n    return x + y\n",
    "b.py": "import a\n\nVALUE = a.add(1, 2)\n",
    "c.py": "def mul(x, y):\n    return x * y\n",
    "notes.md": "# memo\n",
    "test_a.py": """
        import unittest
        import a

        class T(unittest.TestCase):
            def test_add(self):
                self.assertEqual(a.add(2, 3), 5)
        """,
    "test_c.py": """
        import unittest
        import c

        class T(unittest.TestCase):
            def test_mul(self):
                self.assertEqual(c.mul(2, 3), 6)
        """,
    "test_heavy.py": """
        import unittest

        class T(unittest.TestCase):
            def test_heavy(self):
                self.assertTrue(True)
        """,
    "sub/d.py": """
        import os
        import sys
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import c

        X = c.mul(2, 2)
        """,
}


def tree_digest(root):
    h = hashlib.sha256()
    for p in sorted(Path(root).rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def _alive(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return False
    return state != "Z"


def head(out):
    return out.strip().splitlines()[0] if out.strip() else ""


def tests_line(out):
    return next((ln for ln in out.splitlines() if ln.startswith("tests: ")), "")


def summary(out):
    return next((ln for ln in out.splitlines() if "_GATE " in ln), "")


def field(line, key):
    m = re.search(rf"\b{key}=(\S+)", line)
    return m.group(1) if m else None


class GateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fg-contract-"))
        self.root = self.tmp / "tools"
        self.root.mkdir()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.tmpdir = self.tmp / "tmpdir"
        self.tmpdir.mkdir()
        for name, body in FILES.items():
            self.write(name, body)
        (self.root / "fast_gate.json").write_text(json.dumps(MANIFEST))
        shutil.copy(GATE, self.root / "fast_gate.py")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self):
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": str(self.home), "LANG": "C.UTF-8", "TMPDIR": str(self.tmpdir)}

    def write(self, name, body):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body).lstrip("\n"))

    def gate(self, *args, cwd=None, timeout=40):
        env = self.env()
        t0 = time.monotonic()
        r = subprocess.run([sys.executable, str(self.root / "fast_gate.py"), *args],
                           cwd=str(cwd or self.tmp), env=env, capture_output=True,
                           text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr, time.monotonic() - t0


class TestCleanTree(GateCase):
    def test_clean_tree_passes(self):
        code, out, _ = self.gate()
        self.assertEqual(code, 0, out)
        self.assertTrue(head(out).startswith("FAST_GATE PASS"), out)
        self.assertEqual(field(head(out), "tests"), "2(2)", out)

    def test_root_from_own_location_and_tree_untouched(self):
        before = tree_digest(self.root)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        code, out, _ = self.gate(cwd=elsewhere)
        self.assertEqual(code, 0, out)
        self.assertEqual(tree_digest(self.root), before, "gate wrote into the tree")

    def test_home_is_isolated(self):
        self.write("test_c.py", """
            import os, unittest
            class T(unittest.TestCase):
                def test_w(self):
                    open(os.path.expanduser("~/leak.txt"), "w").write("x")
            """)
        code, out, _ = self.gate()
        self.assertEqual(code, 0, out)
        self.assertFalse((self.home / "leak.txt").exists())


class TestBrokenFails(GateCase):
    def test_syntax_error_fails_fast_before_tests(self):
        self.write("c.py", "def mul(x, y)\n    return x * y\n")
        # 構文で落ちたら後段は走らないことを、走れば上限に当たる遅いテストで確かめる。
        self.write("test_a.py", """
            import time, unittest
            class T(unittest.TestCase):
                def test_slow(self):
                    time.sleep(30)
            """)
        code, out, dt = self.gate("--budget", "20")
        self.assertEqual(code, 1, out)
        self.assertIn("stage=compile", head(out))
        self.assertIn("c.py:1", out)
        self.assertLess(dt, 5.0, out)

    def test_undefined_name_fails(self):
        self.write("c.py", "def mul(x, y):\n    return x * yy\n")
        code, out, _ = self.gate("c.py")
        self.assertEqual(code, 1, out)
        self.assertIn("stage=names", head(out))
        self.assertIn("c.py:2: undefined name 'yy'", out)

    def test_lazy_from_import_of_removed_name_fails(self):
        self.write("e.py", """
            def run():
                from c import mul
                return mul(2, 2)
            """)
        self.write("c.py", "def multiply(x, y):\n    return x * y\n")
        code, out, _ = self.gate("c.py")
        self.assertEqual(code, 1, out)
        self.assertIn("stage=names", head(out))
        self.assertIn("e.py:2: 'mul' is not defined in c.py", out)

    def test_names_check_has_no_known_false_positives(self):
        # symtable は「top」という名前の関数を module 扱いし、引数を global と報告する。
        self.write("c.py", """
            class Base:
                def __init__(self):
                    self.v = 1

            class Child(Base):
                def __init__(self):
                    super().__init__()

            def top(which, howmuch):
                return which + howmuch

            def mul(x, y):
                return x * y
            """)
        code, out, _ = self.gate("c.py")
        self.assertEqual(code, 0, out)

    def test_failing_test_is_named(self):
        self.write("c.py", "def mul(x, y):\n    return x + y\n")
        code, out, _ = self.gate("c.py")
        self.assertEqual(code, 1, out)
        self.assertIn("TEST test_c.py", out)
        self.assertIn("FAIL: test_mul", out)

    def test_import_error_in_dependent_module(self):
        self.write("c.py", "def multiply(x, y):\n    return x * y\n")
        code, out, _ = self.gate("c.py")
        self.assertEqual(code, 1, out)
        self.assertIn("IMPORT sub/d.py", out)

    def test_network_is_blocked(self):
        self.write("test_c.py", """
            import socket, unittest
            class T(unittest.TestCase):
                def test_net(self):
                    socket.create_connection(("127.0.0.1", 9), timeout=1)
            """)
        code, out, _ = self.gate("test_c.py")
        self.assertEqual(code, 1, out)
        self.assertIn("network is disabled", out)

    def test_missing_manifest_is_config_error(self):
        (self.root / "fast_gate.json").unlink()
        code, out, _ = self.gate()
        self.assertEqual(code, 2, out)


class TestNarrowing(GateCase):
    def test_unrelated_change_narrows_tests(self):
        code, out, _ = self.gate("c.py")
        self.assertEqual(code, 0, out)
        line = head(out)
        self.assertEqual(field(line, "tests"), "1(1)", out)
        # c を import する sub/d.py も import スモークの対象になる。
        self.assertEqual(field(line, "import"), "2", out)
        self.assertEqual(field(line, "names"), "1", out)

    def test_dependency_selects_its_test(self):
        code, out, _ = self.gate("-v", "a.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(tests_line(out), "tests: ['test_a.py']", out)
        self.assertIn("import: ['a.py', 'b.py']", out)

    def test_non_python_change_runs_nothing_heavy(self):
        code, out, dt = self.gate("notes.md")
        self.assertEqual(code, 0, out)
        line = head(out)
        self.assertEqual(field(line, "import"), "0", out)
        self.assertEqual(field(line, "tests"), "0(0)", out)
        self.assertLess(dt, 3.0, out)

    def test_relative_paths_resolve_against_root(self):
        code, out, _ = self.gate("sub/d.py", cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertEqual(field(head(out), "changed"), "1", out)
        self.assertIsNone(field(head(out), "outside"), out)

    def test_directory_argument_expands(self):
        code, out, _ = self.gate("-v", "sub")
        self.assertEqual(code, 0, out)
        self.assertIn("import: ['sub/d.py']", out)

    def test_full_tier_only_in_full_gate(self):
        _, fast_out, _ = self.gate("-v")
        self.assertNotIn("test_heavy.py", tests_line(fast_out))
        code, full_out, _ = self.gate("--full", "-v")
        self.assertEqual(code, 0, full_out)
        self.assertTrue(summary(full_out).startswith("FULL_GATE PASS"), full_out)
        self.assertIn("test_heavy.py", tests_line(full_out))

    def test_unclassified_test_still_runs(self):
        self.write("test_new.py", """
            import unittest
            class T(unittest.TestCase):
                def test_x(self):
                    self.assertEqual(1, 2)
            """)
        code, out, _ = self.gate("test_new.py")
        self.assertEqual(code, 1, out)
        self.assertIn("TEST test_new.py", out)


BROKEN = "def broken(:\n"
# FILES の .py 7本＋ゲート自身。
BASE_COMPILE = 8


class TestWalkScope(GateCase):
    # 他の道具の実行環境が対象に入ると、全体モードが上限を超える。中身は
    # 構文エラーにしておき、歩行に入れば compile で落ちることで確かめる。

    def set_manifest(self, **extra):
        m = dict(MANIFEST, **extra)
        (self.root / "fast_gate.json").write_text(json.dumps(m))

    def test_venv_children_pruned_but_its_own_scripts_kept(self):
        self.write("slide-venv/pyvenv.cfg", "home = /usr/bin\n")
        self.write("slide-venv/lib/python3.12/site-packages/pkg/mod.py", BROKEN)
        self.write("slide-venv/bin/activate_this.py", BROKEN)
        self.write("slide-venv/include/x.py", BROKEN)
        self.write("slide-venv/share/y.py", BROKEN)
        self.write("slide-venv/make_slides.py", "X = 1\n")
        code, out, _ = self.gate("-v")
        self.assertEqual(code, 0, out)
        self.assertEqual(field(summary(out), "compile"), str(BASE_COMPILE + 1), out)
        self.assertIn("'slide-venv/make_slides.py'", out)

    def test_runtime_trees_without_pyvenv_cfg_pruned_by_name(self):
        self.write("env/lib/python3.11/site-packages/x.py", BROKEN)
        self.write("vendor/dist-packages/y.py", BROKEN)
        self.write("rt/lib64/python3.10/os.py", BROKEN)
        code, out, _ = self.gate()
        self.assertEqual(code, 0, out)
        self.assertEqual(field(head(out), "compile"), str(BASE_COMPILE), out)

    def test_name_pattern_alone_does_not_prune(self):
        # 「-venv」や「lib」という名前だけで落とすと、自前のコードの破損を見逃す。
        self.write("foo-venv/tool.py", BROKEN)
        code, out, _ = self.gate()
        self.assertEqual(code, 1, out)
        self.assertIn("foo-venv/tool.py:1", out)
        self.write("foo-venv/tool.py", "X = 1\n")
        self.write("lib/helper.py", BROKEN)
        code, out, _ = self.gate()
        self.assertEqual(code, 1, out)
        self.assertIn("lib/helper.py:1", out)

    def test_manifest_exclude_prunes_listed_path_only(self):
        self.write("aivisspeech/engine/Linux-x64/engine_internal/m.py", BROKEN)
        self.write("aivisspeech/engine/Linux-x64/engine_internal/pkg/n.py", BROKEN)
        self.write("aivisspeech/engine/keep.py", "X = 1\n")
        self.set_manifest(exclude={
            "aivisspeech/engine/Linux-x64/engine_internal": "bundled runtime"})
        code, out, _ = self.gate("-v")
        self.assertEqual(code, 0, out)
        self.assertEqual(field(summary(out), "compile"), str(BASE_COMPILE + 1), out)
        self.assertIn("'aivisspeech/engine/keep.py'", out)

    def test_manifest_exclude_accepts_a_file(self):
        self.write("gen/big_table.py", BROKEN)
        self.set_manifest(exclude={"gen/big_table.py": "generated"})
        code, out, _ = self.gate()
        self.assertEqual(code, 0, out)

    def test_bad_exclude_entry_is_config_error(self):
        for bad in ({"sub": ""}, {"/abs/path": "x"}, {"../up": "x"}, {"": "x"},
                    ["sub"]):
            self.set_manifest(exclude=bad)
            code, out, _ = self.gate()
            self.assertEqual(code, 2, f"{bad!r}: {out}")
            self.assertIn("stage=config", head(out), out)

    def test_stale_exclude_warns(self):
        # 綴り違いの除外は黙って効かず、上限超過まで気付けないため名指しする。
        self.set_manifest(exclude={"no/such/dir": "gone"})
        code, out, _ = self.gate()
        self.assertEqual(code, 0, out)
        self.assertIn("WARN exclude matches nothing: no/such/dir", out)

    def test_changed_file_under_pruned_dir_is_not_checked(self):
        self.write("slide-venv/pyvenv.cfg", "home = /usr/bin\n")
        self.write("slide-venv/lib/python3.12/site-packages/pkg/mod.py", BROKEN)
        code, out, _ = self.gate("slide-venv/lib/python3.12/site-packages/pkg/mod.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(field(head(out), "import"), "0", out)


class TestTimeout(GateCase):
    def test_budget_exceeded_aborts_and_fails(self):
        self.write("test_c.py", """
            import subprocess, sys, time, unittest
            class T(unittest.TestCase):
                def test_hang(self):
                    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
                    time.sleep(60)
            """)
        code, out, dt = self.gate("--budget", "1", "test_c.py")
        self.assertEqual(code, 3, out)
        self.assertIn("TIMEOUT", head(out))
        self.assertLess(dt, 6.0, out)

    def test_sigterm_kills_children(self):
        self._abort_gate(kill=False)

    def test_sigkill_of_gate_leaves_no_children_or_tmp(self):
        self._abort_gate(kill=True)
        leftovers = list(self.tmpdir.glob("fast_gate-*"))
        self.assertTrue(leftovers, "expected the killed gate's temp dir to remain")
        code, out, _ = self.gate("notes.md")
        self.assertEqual(code, 0, out)
        self.assertEqual(list(self.tmpdir.glob("fast_gate-*")), [],
                         "stale temp dir of a dead gate was not cleaned")

    def _abort_gate(self, kill):
        pidfile = self.tmp / "pids.txt"
        self.write("test_c.py", f"""
            import os, subprocess, sys, time, unittest
            class T(unittest.TestCase):
                def test_hang(self):
                    g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
                    open({str(pidfile)!r}, "w").write(f"{{os.getpid()}} {{g.pid}}")
                    time.sleep(60)
            """)
        env = self.env()
        proc = subprocess.Popen([sys.executable, str(self.root / "fast_gate.py"), "test_c.py"],
                                cwd=str(self.tmp), env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        t_end = time.monotonic() + 10
        while not pidfile.exists() or not pidfile.read_text().strip():
            self.assertLess(time.monotonic(), t_end, "child never started")
            time.sleep(0.05)
        pids = [int(x) for x in pidfile.read_text().split()]
        if kill:
            proc.kill()
        else:
            proc.terminate()
        out, _ = proc.communicate(timeout=10)
        if not kill:
            self.assertEqual(proc.returncode, 3, out)
        t_end = time.monotonic() + 3
        alive = pids
        while alive and time.monotonic() < t_end:
            alive = [p for p in pids if _alive(p)]
            time.sleep(0.05)
        for p in alive:
            os.kill(p, 9)
        self.assertEqual(alive, [], "children survived SIGTERM of the gate")

    def test_import_time_hang_is_cut(self):
        self.write("c.py", "import time\ntime.sleep(60)\n")
        code, out, dt = self.gate("--budget", "1", "c.py")
        self.assertEqual(code, 3, out)
        self.assertLess(dt, 6.0, out)


if __name__ == "__main__":
    unittest.main()
