#!/usr/bin/env python3
"""t3check.py brief の「本人の指示原文」ブロック検査のテスト。

原文ブロックは、本人の言葉を窓口が言い換えずに届けるための欄で、
欠落を機械で落とすのがこの検査の役割。内部関数の形に依存せず、
実ファイル＋subprocess で t3check.py をそのまま叩いて終了コードと
FAIL 行で判定する。
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SCRIPT = str(TOOLS / "bridges" / "t3check.py")

MATERIALS_LINE = "材料の所在： <host-root>/work/scratch/test-material/（INDEX.md から辿る）"

BASE = """## 目的
テスト用の目的。検証対象は原文ブロック検査だけに絞る。

材料の所在： <host-root>/work/scratch/test-material/（INDEX.md から辿る）

## 背景
背景の説明をここに置く。

## 制約
- テスト以外の変更をしないこと

## 手順
1. git fetch origin を行い、origin/main を起点にする
2. Issue の内容を確認する

## 完了条件
- ゲート: 検査が期待どおりの合否を返すこと
- 申告: 未確認・未実施の範囲を末尾に列挙すること
- 結果の判定は三状態（完了／正当な停止／未完了）とする
- 条件の変更: 完了条件を後から変えるときは、変えた内容と理由を記録すること
- 報告: 冒頭に要点ブロック（結論・合否・主要数値を「項目名： 値 （合否）」の形式で列挙）を置き、その後に詳細を書くこと
"""

BASE_CORE = BASE.replace(MATERIALS_LINE + "\n\n", "")

GENBUN = """## 本人の指示原文

原文ブロック＋機械検査でやる

"""

GENBUN_EMPTY = """## 本人の指示原文

"""

DECLARATION = "指示原文：なし（理由：テスト用の合成ブリーフで、本人の直接指示が存在しないため）\n\n"


def run_brief(text, *flags):
    with tempfile.NamedTemporaryFile(
            "w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    proc = subprocess.run([sys.executable, SCRIPT, "brief", path, *flags],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def genbun_fail_lines(out):
    return [l for l in out.splitlines()
            if l.startswith("FAIL") and "指示原文" in l]


class GenbunBlockTest(unittest.TestCase):
    def test_a_block_present_passes(self):
        code, out = run_brief(GENBUN + BASE)
        self.assertEqual(genbun_fail_lines(out), [], out)
        self.assertEqual(code, 0, out)

    def test_b_no_block_no_declaration_fails(self):
        code, out = run_brief(BASE)
        self.assertEqual(code, 1, out)
        self.assertTrue(genbun_fail_lines(out), out)

    def test_c_declaration_passes(self):
        code, out = run_brief(DECLARATION + BASE)
        self.assertEqual(genbun_fail_lines(out), [], out)
        self.assertEqual(code, 0, out)

    def test_d_heading_only_fails(self):
        code, out = run_brief(GENBUN_EMPTY + BASE)
        self.assertEqual(code, 1, out)
        self.assertTrue(genbun_fail_lines(out), out)

    def test_e_strong_mode_still_fails(self):
        # 経路側（第2層）の装置なので、上位モデル向けの --strong でも外さない
        code, out = run_brief(BASE, "--strong")
        self.assertEqual(code, 1, out)
        self.assertTrue(genbun_fail_lines(out), out)

    def test_f_mid_via_for_model_still_fails(self):
        code, out = run_brief(BASE, "--for-model", "<provider-a>-<mid-model>")
        self.assertEqual(code, 1, out)
        self.assertTrue(genbun_fail_lines(out), out)


def size_warn_lines(out):
    return [l for l in out.splitlines()
            if l.startswith("WARN") and "材料の埋め込み" in l]


def material_fail_lines(out):
    return [l for l in out.splitlines()
            if l.startswith("FAIL") and "材料の所在" in l]


class BriefMaterialDeclarationTest(unittest.TestCase):
    """「材料の所在」宣言とサイズ warn（2000-01-01、本人の決定で追加）。

    本人の物差し：材料は全てスナップショット（ワーカー側ファイル）に
    置き、プロンプト／ブリーフは参照だけで軽く保つ。機械側の担保は
    (1) 宣言行が無いブリーフは fail、(2) 所在がワーカー側パスなのに
    本文が目安6,000字を超えたら材料埋め込みの兆候として warn、
    (3) 同梱は理由つき宣言でのみ可、の3点。
    """

    def test_g_long_brief_warns_material_embedding(self):
        filler = "あ" * 6500 + "\n"
        code, out = run_brief(GENBUN + BASE + filler)
        self.assertEqual(code, 0, out)
        self.assertTrue(size_warn_lines(out), out)

    def test_h_short_brief_no_size_warn(self):
        code, out = run_brief(GENBUN + BASE)
        self.assertEqual(code, 0, out)
        self.assertEqual(size_warn_lines(out), [], out)

    def test_i_no_declaration_fails(self):
        code, out = run_brief(GENBUN + BASE_CORE)
        self.assertEqual(code, 1, out)
        self.assertTrue(material_fail_lines(out), out)

    def test_j_embedded_without_reason_fails(self):
        brief = GENBUN + "材料の所在： 同梱\n\n" + BASE_CORE
        code, out = run_brief(brief)
        self.assertEqual(code, 1, out)
        self.assertTrue(material_fail_lines(out), out)

    def test_k_embedded_with_reason_long_no_warn(self):
        decl = "材料の所在： 同梱（理由： 材料が小さく、分離するより同梱が確実なため）\n\n"
        filler = "あ" * 6500 + "\n"
        code, out = run_brief(GENBUN + decl + BASE_CORE + filler)
        self.assertEqual(code, 0, out)
        self.assertEqual(size_warn_lines(out), [], out)

    def test_l_strong_mode_still_fails(self):
        # 経路側（第2層）の装置なので --strong でも外さない（原文と同じ）
        code, out = run_brief(GENBUN + BASE_CORE, "--strong")
        self.assertEqual(code, 1, out)
        self.assertTrue(material_fail_lines(out), out)



def run_provider_b_brief(text):
    with tempfile.NamedTemporaryFile(
            "w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    proc = subprocess.run([sys.executable, SCRIPT, "<provider-b>-brief", path],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


GOOD_PROVIDER_B = """## 最初に必ずやること：シェル接続の確認

サブエージェント10体を原則フル起動すること。対象が10未満なら観点分割や反証枠の増員で10体に揃えること。サブエージェントは遅延ツールから host shell connector を展開して使うこと。初期一覧に無いことを理由に使えないと判断しないこと。各サブエージェントは本作業の着手前に hostname を1回実行して結果を親へ報告すること。

このセッションには host shell connector が接続されている。まず親エージェント自身が hostname を実行し、次に `ssh host-alias help` を実行して確認すること。「接続がアタッチされていない」と判断する前に、必ず上記を実際に試すこと。試さずに停止しないこと。

## 依頼
分類をやってほしい。
"""


class ProviderBBriefTest(unittest.TestCase):
    """Web provider_b ブリーフの ssh 指定検査（2000-01-01、実便4回連続停止）。"""

    def test_good_brief_passes(self):
        code, out = run_provider_b_brief(GOOD_PROVIDER_B)
        self.assertEqual(code, 0, out)

    def test_bad_ssh_form_fails(self):
        bad = GOOD_PROVIDER_B.replace(
            "`ssh host-alias help`",
            "`ssh -F /dev/null -i ~/.ssh/host_eval_key "
            "-o IdentitiesOnly=yes host-alias@<tailnet-ip> help`")
        code, out = run_provider_b_brief(bad)
        self.assertEqual(code, 1, out)
        self.assertIn("鍵ファイル直接指定", out)
        self.assertIn("-F /dev/null", out)

    def test_at_mention_fails(self):
        code, out = run_provider_b_brief(
            GOOD_PROVIDER_B.replace("host shell connector が",
                                "@host shell connector が"))
        self.assertEqual(code, 1, out)
        self.assertIn("@メンション", out)

    def test_missing_declaration_and_probe_fails(self):
        code, out = run_provider_b_brief(
            "## 依頼\nHost のシェル接続を使って `ssh host-alias help` で確認してほしい。\n")
        self.assertEqual(code, 1, out)
        self.assertIn("接続宣言がない", out)
        self.assertIn("疎通確認手順がない", out)
        self.assertIn("誤判定防止", out)

    def test_no_shell_research_brief_passes(self):
        code, out = run_provider_b_brief(
            "サブエージェント10体を原則フル起動すること。対象が10未満なら"
            "観点分割や反証枠の増員で10体に揃えること。\n\n"
            "## 依頼\n公開情報を調べて出典付きで報告してほしい。\n")
        self.assertEqual(code, 0, out)




def budget_warn_lines(out, needle):
    return [l for l in out.splitlines()
            if l.startswith("WARN") and needle in l]


class BudgetSeparationWarnTest(unittest.TestCase):
    """予算3帯・調査/編集分離の warn（2000-01-01相談の機械化）。

    全て warn 止まりで、終了コードは 0 のまま（fail 条件は不変）。
    """

    def brief(self, extra="", profile=None):
        head = f"budget_profile: {profile}\n\n" if profile else ""
        return head + GENBUN + BASE + extra

    def test_many_edit_items_warns(self):
        extra = ("\n## やること\n1. Aを修正する\n2. Bを修正する\n"
                 "3. Cを修正する\n4. Dを修正する\n")
        code, out = run_brief(self.brief(extra))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "密結合1〜3項目"), out)

    def test_three_edit_items_no_warn(self):
        extra = ("\n## やること\n1. Aを修正する\n2. Bを修正する\n"
                 "3. Cを修正する\n")
        code, out = run_brief(self.brief(extra))
        self.assertEqual(code, 0, out)
        self.assertEqual(budget_warn_lines(out, "密結合1〜3項目"), [], out)

    def test_mixed_research_and_edit_warns(self):
        code, out = run_brief(self.brief(
            "\n## 追加作業\n原因を調査して修正すること\n"))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "混載"), out)

    def test_mixed_with_bundled_research_no_warn(self):
        code, out = run_brief(self.brief(
            "\n## 追加作業\n原因を調査して修正すること。"
            "調査結果は同梱済みで対象箇所は確定している\n"))
        self.assertEqual(code, 0, out)
        self.assertEqual(budget_warn_lines(out, "混載"), [], out)

    def test_exec_heavy_without_checkpoint_warns(self):
        code, out = run_brief(self.brief(
            "\n## 追加\n対象を実装すること\n", profile="exec-heavy"))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "チェックポイント"), out)

    def test_xl_with_checkpoint_no_warn(self):
        code, out = run_brief(self.brief(
            "\n## 追加\n対象を実装すること。1項目ごとに適用して保存し、"
            "進捗追記すること\n", profile="XL"))
        self.assertEqual(code, 0, out)
        self.assertEqual(budget_warn_lines(out, "チェックポイント"), [], out)

    def test_low_profile_edit_warns(self):
        for profile in ("S", "M"):
            code, out = run_brief(self.brief(
                "\n## 追加\n対象を実装すること\n", profile=profile))
            self.assertEqual(code, 0, out)
            self.assertTrue(
                budget_warn_lines(out, "サーキットブレーカー"), out)

    def test_exec_standard_edit_no_low_warn(self):
        code, out = run_brief(self.brief(
            "\n## 追加\n対象を実装すること\n", profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertEqual(
            budget_warn_lines(out, "サーキットブレーカー"), [], out)

    def test_test_edit_without_allow_warns(self):
        code, out = run_brief(self.brief(
            "\n## 追加\ntest_foo.py のテストを修正すること\n",
            profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "test_edit_allow"), out)

    def test_test_edit_with_allow_no_warn(self):
        code, out = run_brief(
            "test_edit_allow: test_*.py\n" + self.brief(
                "\n## 追加\ntest_foo.py のテストを修正すること\n",
                profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertEqual(budget_warn_lines(out, "test_edit_allow"), [], out)

    def test_long_test_wait_without_wallclock_warns(self):
        code, out = run_brief(self.brief(
            "\n## 追加\ntests/run.sh の全テスト全通過を確認すること\n",
            profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "wallclock: heavy"), out)

    def test_ci_wait_without_wallclock_warns(self):
        code, out = run_brief(self.brief(
            "\n## 追加\ngh pr checks でCI全通過を待つこと\n",
            profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "wallclock: heavy"), out)

    def test_long_wait_with_wallclock_heavy_no_warn(self):
        code, out = run_brief(
            "wallclock: heavy\n" + self.brief(
                "\n## 追加\nCI全通過を待つこと\n",
                profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertEqual(budget_warn_lines(out, "wallclock: heavy"), [], out)

    def test_long_wait_externalized_no_warn(self):
        code, out = run_brief(self.brief(
            "\n## 追加\nCI終端監視は窓口側で行い、便は待たないこと\n",
            profile="exec-standard"))
        self.assertEqual(code, 0, out)
        self.assertEqual(budget_warn_lines(out, "wallclock: heavy"), [], out)

    def test_audit_without_audit_profile_warns(self):
        code, out = run_brief(self.brief(
            "\n## 追加\n全ファイルを精読して監査すること\n",
            profile="recon"))
        self.assertEqual(code, 0, out)
        self.assertTrue(budget_warn_lines(out, "budget_profile: audit"),
                        out)

    def test_audit_with_audit_profile_no_warn(self):
        code, out = run_brief(
            "budget_reason: 全件精読\n" + self.brief(
                "\n## 追加\n全ファイルを精読して監査すること\n",
                profile="audit"))
        self.assertEqual(code, 0, out)
        self.assertEqual(
            budget_warn_lines(out, "budget_profile: audit"), [], out)

    def test_low_profile_read_only_no_warn(self):
        code, out = run_brief(self.brief(
            "\n## 追加\n読み取り専用で確認し、修正しないこと\n",
            profile="S"))
        self.assertEqual(code, 0, out)
        self.assertEqual(
            budget_warn_lines(out, "サーキットブレーカー"), [], out)

def hanron_warn_lines(out):
    return [l for l in out.splitlines()
            if l.startswith("WARN") and "反論枠" in l]


class HanronWakuTest(unittest.TestCase):
    """反論枠 warn（2000-01-01）：信号語がある便だけ発火する。"""

    def test_planning_brief_without_hanron_warns(self):
        code, out = run_brief(
            GENBUN + BASE + "\n## 追加\n新しい仕組みの企画を立てること\n")
        self.assertEqual(code, 0, out)
        self.assertTrue(hanron_warn_lines(out), out)

    def test_planning_brief_with_hanron_no_warn(self):
        code, out = run_brief(
            GENBUN + BASE
            + "\n## 追加\n新しい仕組みの企画を立てること\n"
            + "反論枠：着手前に「この企画のどこがまずいと思う？」へ答え、"
            + "弱点と死角を挙げること\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(hanron_warn_lines(out), [], out)

    def test_planning_brief_with_declaration_no_warn(self):
        code, out = run_brief(
            GENBUN + BASE
            + "\n## 追加\n新しい仕組みの企画を立てること\n"
            + "反論枠：なし（理由：既に反論済みの企画の続きのため）\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(hanron_warn_lines(out), [], out)

    def test_small_brief_without_signal_no_warn(self):
        code, out = run_brief(GENBUN + BASE)
        self.assertEqual(code, 0, out)
        self.assertEqual(hanron_warn_lines(out), [], out)


class FrontierModeTest(unittest.TestCase):
    """<frontier-model>/<strong-model> 宛ては最小限（2000-01-01 本人の決定）。"""

    MINIMAL = ("材料の所在： 同梱（理由： リンクは本文に明記）\n\n"
               + GENBUN + "聴いて評価して。\n")

    def test_minimal_brief_passes_without_warns(self):
        for model in ("<frontier-model>"):
            code, out = run_brief(self.MINIMAL, "--for-model", model)
            self.assertEqual(code, 0, out)
            self.assertIn("selected_mode=frontier", out)
            self.assertIn("warns=0", out)

    def test_boilerplate_warns(self):
        code, out = run_brief(
            self.MINIMAL + "判定は三状態で、冒頭に要点ブロックを置くこと\n",
            "--for-model", "<frontier-model>")
        self.assertEqual(code, 0, out)
        self.assertIn("frontier宛てに定型句", out)


if __name__ == "__main__":
    unittest.main()
