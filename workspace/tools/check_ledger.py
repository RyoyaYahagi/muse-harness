"""送信前チェック群の共通仕上げ：実行証跡の台帳記録と、限界の一文の併記。

- 証跡：実行のたびに台帳ファイル（JSONL）へ1行残す。
  「チェックしたはずなのに証跡がない」事態を後から検出できるように
  するため（機械化のデメリット対策の一環）。
- 限界併記：各チェックの出力末尾に、そのチェックが見ていないものを
  1行で出す。偽の安心（通過＝正しいと思い込む）への対策。
台帳への記録に失敗してもチェック自体は止めない（終了コードは変えない）。
ただし失敗は stderr に出して静かにしない。
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

LEDGER = Path(os.environ.get("CHECK_LEDGER_PATH",
               Path.home() / "hooks" / "state" / "check-ledger.jsonl"))
JST = timezone(timedelta(hours=9))

LIMITS = {
    "lang_mix_check": "漢字を共有する中国語と、ラテン文字で書かれた外国語は検出できない。単独1文字の混入は既定では対象外",
    "pbcopy_check": "その文面が貼り付け依頼かどうかの判定はしない。フェンス付きコードブロック内だけが対象",
    "propernoun_check": "漢字の未知造語は普通名詞と判定されて素通りし得る。通過は固有名詞が全て正しい保証にはならない",
    "numeric_check": "言い換えられた数値表現と、符号の意味反転は検出できない",
    "citation_coverage_check": "文単位で出典の有無だけを見る。出典と主張の意味レベルの一致は判定できない",
    "citation_link_check": "リンクの有無とURLの一致までが対象。マーカーIDとURLの対応の正しさは内容照合が担当する",
}


def _draft_from_argv():
    argv = sys.argv
    if "--draft" in argv:
        i = argv.index("--draft")
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def finish(tool: str, code: int) -> int:
    limit = LIMITS.get(tool)
    if limit:
        print(f"限界: {limit}")
    try:
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "ts": datetime.now(JST).isoformat(timespec="seconds"),
            "tool": tool,
            "draft": _draft_from_argv(),
            "exit_code": code,
            "result": "ok" if code == 0 else "ng",
        }
        with open(LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception as e:  # 台帳の失敗でチェックを止めない。ただし静かにしない
        print(f"警告: 証跡台帳への記録に失敗（{e}）", file=sys.stderr)
    return code
