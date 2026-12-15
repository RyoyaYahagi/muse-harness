#!/usr/bin/env python3
"""brief_template.py — ブリーフ雛形の出力 CLI（一般化版）。

委譲ブリーフを書くたびに手順書本体を読み直す代わりに、宛先の
能力層とタスク種別に必要な定型見出し・制約・予算宣言だけ
（約2〜3KB）を stdout に出す。正本は手順書側で、本ファイルは
その抜粋の機械化。正本が変わったらここも合わせる。

使い方:
  brief_template.py --tier <tier> --task <kind>
  brief_template.py --list-tasks

能力層は frontier / strong / mid / other / standard の5つで、
具体的なモデル名への対応付けは利用側の設定に置く（この雛形は
モデル名を知らない）。タスク種別は派遣側の種別集合と揃える。
出力はそのままブリーフの骨格として使える形で、<> を埋める。
ローカル側の絶対パスは出力に含めない（送信前検査の対象のため）。
"""
import argparse
import sys

TIERS = ("frontier", "strong", "mid", "other", "standard")

TASKS = ("design", "final-check", "final", "final-confirmation",
         "judgement", "judgment", "decision", "opinion",
         "consultation", "implementation", "implement", "merge",
         "execution", "read-only", "readonly", "read", "light-check")

_BUDGET = {
    "read-only": "recon", "readonly": "recon", "read": "recon",
    "light-check": "recon",
    "implementation": "exec-standard", "implement": "exec-standard",
    "execution": "exec-standard", "merge": "exec-standard",
    "design": "exec-heavy", "final-check": "exec-heavy",
    "final": "exec-heavy", "final-confirmation": "exec-heavy",
    "judgement": "exec-heavy", "judgment": "exec-heavy",
    "decision": "exec-heavy", "opinion": "exec-heavy",
    "consultation": "exec-heavy",
}

_TASK_LINES = {
    "implementation": [
        "- 実装は red-first（失敗するテスト→実装→検証）。関連テスト全通過と CI 終端を確認してから報告する",
        "- 意図の記録：判断点（逸脱・選択・省略・曖昧さ解消）の意図と前提／トレードオフを、コードや文書の適切な場所に適切な量だけ残す。自明な要素には書かない",
        "- step 0：git fetch origin し、起点を origin/main にして、その SHA を報告の冒頭に含める",
    ],
    "read-only": [
        "- 読み取り専用。ファイル・設定・外部状態を変更しない",
        "- 出典と検証：数値・固有名詞・日付には根拠（ファイルパスと行、または URL と該当箇所）を主張ごとに付ける。付けられないものは「未確認」と明記する",
    ],
    "judgement": [
        "- 前提監査：判定の前に、対象の実物（差分・ログ・一次情報）を自分で確かめる。申告を証拠にしない",
        "- 結論は三状態（合格／条件付き／不合格など対象に合う形）で、根拠と残る不確実性を分けて書く",
    ],
    "design": [
        "- 反論枠：着手前に「この企画のどこがまずいと思う？」へ答え、弱点と死角を挙げる。出た弱点は潰すか残す理由を1行残す",
        "- 代替案を最低2つ、根拠つきで比べる。今の方向が他より良いと言える根拠を常に持つ",
    ],
}
_TASK_LINES["implement"] = _TASK_LINES["implementation"]
_TASK_LINES["execution"] = _TASK_LINES["implementation"]
_TASK_LINES["merge"] = _TASK_LINES["implementation"]
_TASK_LINES["readonly"] = _TASK_LINES["read-only"]
_TASK_LINES["read"] = _TASK_LINES["read-only"]
_TASK_LINES["light-check"] = _TASK_LINES["read-only"]
for _k in ("final-check", "final", "final-confirmation", "judgment",
           "decision", "opinion", "consultation"):
    _TASK_LINES[_k] = _TASK_LINES["judgement"]


def render(tier, task):
    """能力層 × タスク種別の雛形（約2〜3KB）を返す。"""
    task = (task or "").strip().lower()
    tier = (tier or "").strip().lower()
    if task not in TASKS:
        raise ValueError(
            f"--task must be one of {sorted(TASKS)}, got {task!r}")
    if tier not in TIERS:
        raise ValueError(
            f"--tier must be one of {list(TIERS)}, got {tier!r}")
    budget = _BUDGET[task]
    if tier == "frontier":
        # 最上位層宛ては最小限：定型見出し・制約・完了条件・
        # 報告形式を付けない
        return "\n".join([
            f"budget_profile: {budget}",
            "",
            "材料の所在： <ワーカー側パス>（同梱せざるを得ない場合は"
            "「材料の所在： 同梱（理由： …）」）",
            "",
            "## 依頼者の指示原文",
            "",
            "<指示文面をそのまま。無ければこの節を消し、"
            "「指示原文：なし（理由：…）」の宣言行を置く>",
            "",
            "<指示を最小限に。目的・制約・完了条件の定型は付けない>",
            "",
        ])
    lines = [f"budget_profile: {budget}"]
    if budget == "exec-heavy":
        lines.append("budget_reason: <XL が要る理由を1行>")
    lines += [
        "",
        "材料の所在： <ワーカー側パス>（同梱せざるを得ない場合は"
        "「材料の所在： 同梱（理由： …）」）",
        "",
        "## 依頼者の指示原文",
        "",
        "<指示文面をそのまま。無ければこの節を消し、"
        "「指示原文：なし（理由：…）」の宣言行を置く。"
        "本文と食い違ったら原文が正>",
        "",
        "## 目的",
        "",
        "<到達したい状態を書く。手段の列挙にしない>",
        "",
        "## 背景／前提",
        "",
        "<前提・既存決定・材料の読み順。事実は実物が正、"
        "意図と受け入れ条件は Issue が正>",
        "",
        "## 制約",
        "",
        "- 触ってよい範囲／触らない範囲：<対象ファイル・対象外を明示>",
        "- 取り消せない操作（送信・購入・削除・公開・課金）の直前で"
        "止めて報告する",
        "- 材料は本文に埋め込まず、所在のパスから自分で辿って読む",
    ]
    if tier == "standard":
        lines.append(
            "- 着手前に Issue を読み直す。ブリーフと食い違ったら "
            "Issue が正とし、止まって報告する")
    elif tier == "mid":
        lines.append(
            "- 着手前に Issue を読み直す。実物や Issue と食い違ったら"
            "止めて報告する")
    else:  # strong / other: 最小契約
        lines.append(
            "- 着手前に Issue を読み直す。事実は実物が正、意図と"
            "受け入れ条件は Issue が正。目的が実物の事実と両立しない"
            "と分かったら、代替手段を主案として添えて止めて報告する")
    lines += _TASK_LINES[task]
    lines += [
        "",
        "## 完了条件",
        "",
        "- ゲート: <全合格が必須の二値条件>",
        "- 項目: <項目ごとに合格条件を1行。観測できる形で>",
        "- 評価方法: <誰が・何で・いつ判定するか。申告と何を照合するか>",
        "- 申告: 未確認・未実施・調べていない範囲を、成果物の末尾に"
        "列挙すること",
        "- 完了とみなさない例: <この種別で実際に起きた"
        "「終わったように見えて未完了」の形>",
        "- 条件の変更: 完了条件を後から変えるときは、変えた内容と"
        "理由を記録すること",
        "- 結果の判定は三状態（完了／正当な停止／未完了）。"
        "正当な停止は理由・止まった地点・次の選択肢を書く",
        "",
        "## 報告形式",
        "",
    ]
    if tier in ("mid", "standard", "other"):
        lines += [
            "- 冒頭に要点ブロック（結論・合否・主要数値を"
            "「項目名： 値 （合否）」の固定形式で列挙、3KB以内）。"
            "結論・合否・主要数値は要点の先頭に置く",
            "- 要点ブロックの後に詳細。申告（未確認・未実施）は末尾",
        ]
    else:
        lines += [
            "- 結論・合否・主要数値を冒頭3KB以内に置く"
            "（回収側は冒頭の抜粋＋全文パスで受け取る）",
            "- 詳細はその後に。申告（未確認・未実施）は末尾に列挙する",
        ]
    if tier == "other":
        lines += [
            "",
            "## Summary",
            "",
            "<英語の構造サマリ（見出し・手順・担当だけ）。"
            "数値・制約・モダリティは日本語原文にのみ置く>",
        ]
    lines += [
        "",
        "<!-- 雛形の正本は委譲手順書。送信前検査は派遣側が"
        "自動実行する -->",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tier", default="")
    ap.add_argument("--task", default="")
    ap.add_argument("--list-tasks", action="store_true")
    args = ap.parse_args(argv)
    if args.list_tasks:
        print("\n".join(sorted(TASKS)))
        return 0
    if not args.tier or not args.task:
        ap.error("--tier <tier> --task <kind> が必要"
                 "（種別一覧は --list-tasks）")
    try:
        sys.stdout.write(render(args.tier, args.task))
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
