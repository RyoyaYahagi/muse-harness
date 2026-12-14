---
type: guide
title: データフロー図 汎用キット
description: stack-diagram でデータフロー図を作る・更新するための共通部品一式（テンプレート・共通CSS・チェックリスト）
tags: [dataflow, diagram, kit]
timestamp: 2000-01-01
---

# データフロー図 汎用キット

あるシステムの図で作った作法を、他のシステムでも使い回せる形に固めたもの。
運用ルール（いつ更新するか・見せ方）はエージェント運用ルールの文書側にあり、ここは実務部品の置き場。

## 中身

- `template-draft.html`：土台テンプレート。stack-diagram の基本CSS＋共通CSS（下記）投入済み。見出し・グループ・ノード・凡例・注記カード（正と書き手／部品ごとの目的・なぜ／失敗時／読み方）の型が入っている。プレースホルダを埋めて使う
- `diagram-extras.css`：ハイライト（オレンジ）／変更バッジ／ゴースト（削除部品の破線グレー）／変更メモの共通CSS。単体でも使える
- `checklist.md`：新規作成の聞き取り6点、節目更新の手順、納品チェック
- `build.py`／`render_png.py`：ビルドと PNG 書き出しのスクリプト。第三者（caru-ini の stack-diagram スキル）の公開スクリプトで、MIT ライセンス。ライセンス全文と著作権表示は `LICENSE-stack-diagram.txt` を参照。`template-draft.html` の基本CSSも同じ stack-diagram 由来で、同ライセンスが適用される
- 注意：`render_png.py` は原文のままで、`/tmp/libs` があれば LD_LIBRARY_PATH の先頭に加え、Chromium を `--no-sandbox` で起動する

## 使い方

1. テンプレートをコピーしてドラフトにし、アイコンを用意する（ブランドは stack-diagram スキル側の fetch_icons.py（このキットには同梱していない）、汎用は Lucide。製品でないものに他社のブランドロゴを使わない）
2. checklist.md の聞き取り6点で材料を集め、座標を手で置く
3. ビルドと PNG 書き出しは同梱の build.py / render_png.py（stack-diagram スキルのスクリプト）。PNG への 72 dpi の埋め込みは PIL で手作業で行う。テンプレートのフォント用トークン（`%%FONT_DISPLAY%%`／`%%FONT_JBM%%`）の置き換えには build.py の `--fonts` でフォントの所在を渡す（フォント自体は同梱していない）
4. 更新時は `dataflow_diff_check.py` で候補を出してから、ルールに従って周辺更新＋ハイライト＋変更メモ

## 機械化の線引き

- 機械化済み：節目候補の検知（dataflow_diff_check.py）、ビルド・PNG化
- 手作業で残す：PNG への 72 dpi 埋め込み（PIL で dpi=(72,72) を指定する）
- 判断として残す：節目に当たるかの判定、レイアウト（座標）、変更メモの文面、注記の「なぜ」
- あえて自動化しない：レイアウトの自動配置（頻度が低く、近さの意味付け自体が判断のため）
