#!/usr/bin/env python3
"""env_vault_localize の回帰テスト（合成値のみ）。

実行: python3 -m unittest test_env_vault_localize （tools/ で）
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "env_vault_localize", TOOLS / "env_vault_localize.py")
loc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loc)


class TestLocalize(unittest.TestCase):
    def _tree(self, tmp):
        repo = Path(tmp) / "repo"
        (repo / "sub").mkdir(parents=True)
        (repo / "a.py").write_text(
            'HOST = "<tailnet-host>"\nPORT = 10010\n'
            'BIG = 100100\nMODEL = "<strong-model>"\n')
        (repo / "sub" / "b.py").write_text('MODEL = "<strong-model>"\n')
        return repo

    def test_embed_and_per_file_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._tree(tmp)
            cfg = {
                "env": {"BRIDGES_HOST": "host.example"},
                "replacements": {"<tailnet-host>": "host.example",
                                 "10010": "10010",
                                 "<strong-model>": "model-global"},
                "files": {"sub/b.py": {"replacements":
                                       {"<strong-model>": "model-b"}}},
                "required": ["<tailnet-host>", "<strong-model>"],
            }
            out = Path(tmp) / "out"
            stats = loc.localize(repo, out, cfg)
            a = (out / "a.py").read_text()
            self.assertIn('"host.example"', a)
            self.assertIn("PORT = 10010", a)
            self.assertIn("BIG = 100100", a)  # 部分文字列は置換しない
            self.assertIn('"model-global"', a)
            self.assertIn('"model-b"', (out / "sub" / "b.py").read_text())
            self.assertEqual(stats["unresolved"], {})
            self.assertIn("BRIDGES_HOST=host.example",
                          (out / ".env.local").read_text())

    def test_unresolved_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._tree(tmp)
            stats = loc.localize(repo, Path(tmp) / "out",
                                 {"required": ["<strong-model>"]})
            self.assertIn("<strong-model>", stats["unresolved"])

    def test_out_inside_repo_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._tree(tmp)
            with self.assertRaises(SystemExit):
                loc.localize(repo, repo / "out", {})


if __name__ == "__main__":
    unittest.main()
