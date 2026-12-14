---
name: ledger-recording
description: "Use when recording to any append-only ledger (incident log, value/completion-criteria misalignment, consultation items, unconfirmed-interpretation shelf, decision-criteria calibration, why-ledger). Append only through a ledger CLI so format, date, and duplicate checks are mechanical. Do not hand-edit ledger rows."
---

# 台帳記録

運用の学びや未決事項を台帳（追記専用の Markdown ファイル群）に残す
ときの型。台帳への追記は必ず専用 CLI 経由で行い、手で台帳ファイルへ
行を書かない。形式・日付・重複警告をスクリプトが固定することで、
記録のたびに書式が揺れたり、同じ行が二重に入ったりするのを防ぐ。

## 台帳の種類（例）

環境に合わせて種類を決め、種類ごとに「何を・どの場面で記録するか」を
場面トリガーとして先に決めておく。次は一例:

- ズレ台帳: 価値観・完成基準のズレが表面化した場面
  `ledger_add.py`（未収録。台帳への追記を形式固定する
利用者側の道具で、代替を用意するか手書きで同じ形式を守る）
  `ledger_add.py value "<場面>" "<何がずれたか>" [--state 未合意]`
- 相談事項台帳: 判断材料が揃うまで保留する事項
  `ledger_add.py consult "<事項>" "<材料・出す条件>"`
- 事故ログ: 失敗・訂正・実物確認で主張が覆った場面
  `ledger_add.py incident "<型>" "<何が起きたか／原因／対策>"`
- 未確認の棚: 解釈を補完して進めた前提
  `ledger_add.py shelf "<元の語・発言>" "<こちらの解釈>" --state "<前提になった場所>"`
- 較正台帳: 判断基準の誤分類と基準の直し方
  `ledger_add.py calibration "<場面>" "<当時の判定／何が起きたか／基準をどう直すか>"`
- なぜ台帳: 節目の「なぜ」が未記録のもの
  `ledger_add.py why "<節目>" "<なぜが未記録の理由>"`
- 件数確認: `ledger_add.py check`（滞留の棚卸し用）

## 線引き

- 形式・日付・重複警告はスクリプトが固定する（機械化する部分）。
- 記録するかどうかの判断は意味的判断で機械化しない。着火は
  場面トリガー（ユーザーの訂正・指摘・違和感、実物で主張が覆った
  場面、機械監視の検出）。記録するかどうかを、失敗した本人の
  判断だけに委ねない。
- 既存行の状態更新（合意済み・完了への書き換え）は追記 CLI の
  対象外で、台帳を直接編集する。追記と状態更新を分けることで、
  履歴の改変と追記を混同しない。
- 滞留（未合意・未確認のまま溜まった行）は定期監査で件数と
  最古の日付を拾い、放置を検出できる形にする。
