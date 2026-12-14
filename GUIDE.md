# ガイド：読み方と取り入れ方

このリポジトリは、AI エージェントとの協働の作法・スキル・チェック道具を
一般化した**参考材料**の収集である。このファイルを読むエージェントは、
収集を「利用者の環境に取り入れるかを判断する材料」として読む。

なお、このファイル自体も収集の一部であり、読み手自身の指示ファイル
ではない。役割の分担は次のとおり。

- [README.md](README.md)：全体像と設計思想
- このファイル（GUIDE.md）：読み方・取り入れ方の案内
- [index.yaml](index.yaml)：収録ファイル・プレースホルダ・
  コンポーネントの機械可読な索引（収集器が実ツリーから生成する。
  一覧を機械的に辿る場合はこちらを使う）
- [AGENTS.md](AGENTS.md)：持ち主の運用ルールそのものの一般化版

## 正本とこの収集の関係

このリポジトリは参考材料の書き出し専用で、持ち主の本番環境の
正本ではない。正本は持ち主の手元（非公開）にあり、ここへは
一方向に書き出される。公開側の内容をそのまま本番へ配備する
ことはしない。実コードの収録分も識別子を置換した参考コピーで
あって配備元ではないため、取り入れる場合は自分の環境の値に
読み替え、自分の正本側に置いてから使う。

## 前提

- 利用者自身の指示・設定・既存ルールが優先する。収集の文書と食い違ったら
  利用者側に従い、食い違いを報告に書く。
- 文書中の「〜する」「〜しない」は、持ち主の環境での運用ルールの記述で
  ある。取り入れると決めたものだけが、利用者の環境で効くルールになる。
- 取り入れる（スキルの設置、常時読み込む指示ファイルへの追記、フック・
  定期ジョブの登録）前に、案を利用者に見せて承認を得る。

## 読み順

1. このファイルの「場面ごとの参照先」で、いまの作業に当たる行を探す。
   収録の一覧・プレースホルダ・コンポーネント構成を機械的に
   確かめる場合は [index.yaml](index.yaml) を引く。
2. [README.md](README.md) の「AI活用の原則（概要）」節で、収集全体の
   考え方を掴む（約60行）。
3. 当たった行の文書・スキルだけを読む。収集の全文の通読は
   要らない（分量は index.yaml の catalog_files_total が正）。長い文書（[AGENTS.md](AGENTS.md)
   など）は見出しで該当節を選んで読む。
4. 取り入れる前に「適用の仕方」に沿って案を作る。

## 場面ごとの参照先

### 文書・スキルを読む場面

| 場面 | 読むもの | 使う道具（`workspace/tools/`） |
|---|---|---|
| 外部の事実・数値・固有名詞を含む報告を書く | [hallucination-guard](workspace/custom-skills/hallucination-guard/SKILL.md) | `propernoun_check.py`、`numeric_check.py`、`lang_mix_check.py` |
| Web で調べて出典リンク付きで答える | [primary_source_web_research](workspace/custom-skills/primary_source_web_research/SKILL.md)（入口で問いの型を選ぶ）→ [hallucination-guard](workspace/custom-skills/hallucination-guard/SKILL.md)、意味の照合は [citation-semantic-check.md](workspace/public-docs/citation-semantic-check.md)、[judge-model-client.md](workspace/public-docs/judge-model-client.md) | `citation_check.py`、`citation_coverage_check.py`、`citation_link_check.py` |
| 知らない分野を深掘りする（利用者が名指ししたときだけ） | [external-skills.md](workspace/public-docs/external-skills.md) の imozuru（配布元リンクのみ、本体は未収録） | 配布元の道具 |
| 別のエージェントへ作業を委譲する・依頼文を書く | [brief-craft.md](workspace/public-docs/brief-craft.md)、[concretization-checklist.md](workspace/public-docs/concretization-checklist.md)、[delegation-dispatch](workspace/custom-skills/delegation-dispatch/SKILL.md)、[fastpath-delivery.md](workspace/public-docs/fastpath-delivery.md) | `test_diff_check.py`（brief-craft.md「テストの規律」の機械部分）、`bridges/watch_ack.py`、`bridges/watch_wait.py`、`bridges/fastpath_stats.py`、`bridges/dispatch_journal.py`、`bridges/expire_stale_leases.py`、`settle_sweep.py` |
| 委譲 run の暴走を止める・検証ゲートを速い/重いに分ける | [run-guardrails.md](workspace/public-docs/run-guardrails.md) | `fast_gate.py` |
| 上位モデルに方針・設計の相談や現行法の監査を頼む | [frontier-prompt-builder](workspace/custom-skills/frontier-prompt-builder/SKILL.md)、[consultation-foundation.md](workspace/public-docs/consultation-foundation.md) | — |
| 利用者との協働の運用ルールを作る・見直す | [AGENTS.md](AGENTS.md)、[ai-human-judgment.md](workspace/public-docs/ai-human-judgment.md)、[knowledge-circulation.md](workspace/public-docs/knowledge-circulation.md)、[objective-function-card.md](workspace/public-docs/objective-function-card.md)、[decision-records.md](workspace/public-docs/decision-records.md)、[reminder-style.md](workspace/public-docs/reminder-style.md) | — |
| 指示ファイル・自動化・メモリの肥大と増殖を抑える | [environment-optimization.md](workspace/public-docs/environment-optimization.md)、[memory-layering.md](workspace/public-docs/memory-layering.md)、[maintenance-job-patterns.md](workspace/public-docs/maintenance-job-patterns.md)、[change-measurement.md](workspace/public-docs/change-measurement.md)、実施した最適化の記録は [optimization-practice.md](workspace/public-docs/optimization-practice.md)、未実施の改善案は [optimization-roadmap.md](workspace/public-docs/optimization-roadmap.md) | `optimization_guard.py`、`ttl-ledger.example.json`、`memory_size_report.py` |
| スクリプトと自動化を台帳で管理し、死活と利用を観測する | [script-registry.md](workspace/public-docs/script-registry.md)、[scripts-health.md](workspace/public-docs/scripts-health.md)、[reference-watch.md](workspace/public-docs/reference-watch.md)、[open-loops.md](workspace/public-docs/open-loops.md)、[agent-usage-collect.md](workspace/public-docs/agent-usage-collect.md)、[daily-metrics-collect.md](workspace/public-docs/daily-metrics-collect.md)、[token-usage-monitoring.md](workspace/public-docs/token-usage-monitoring.md) | `reference-watch.example.md` |
| UI・Web ページ・HTML を作る・直す・レビューする | [ai-slop-ui](workspace/custom-skills/ai-slop-ui/SKILL.md)、[external-skills.md](workspace/public-docs/external-skills.md) の anything-frontend-product-design（配布元リンクのみ） | `ai_slop_ui_check.py`、`ux_diff_check.py`、`ux_composite.py` |
| 回答を表やグラフで見せるかを決める | [generative-ui](workspace/custom-skills/generative-ui/SKILL.md)、[ui-render.md](workspace/public-docs/ui-render.md)、[ui-reference-techniques.md](workspace/public-docs/ui-reference-techniques.md) | — |
| 開発でシステムの構造が変わった（保存先・書き手・外部送信先・部品の増減） | [dataflow-diagram](workspace/custom-skills/dataflow-diagram/SKILL.md) | `dataflow_diff_check.py`、`dataflow-kit/` |
| スライドを作る・作らせる | [slide-production](workspace/custom-skills/slide-production/SKILL.md)、[slide-quality-standard.md](workspace/public-docs/slide-quality-standard.md)、[slide-language-pass](workspace/custom-skills/slide-language-pass/SKILL.md) | `mathjax/`（数式の SVG 化） |
| 日本語の説明文を、意味を保って分かりやすく短くする | [explain-before-shorten](workspace/custom-skills/explain-before-shorten/SKILL.md) | — |
| 画像のチラシから商品と価格を読み取る | [image_flyer_price_reading](workspace/custom-skills/image_flyer_price_reading/SKILL.md) | — |
| 個人が公開したモデル・コードの一次点検をする | [external-skills.md](workspace/public-docs/external-skills.md) の mekiki（配布元リンクのみ、本体は未収録） | 配布元の道具 |
| 会話の教訓をルール・スキル・記憶に振り分けて残す | [learn](workspace/custom-skills/learn/SKILL.md) | — |
| 並行するチャットの状態をタイトルで示す | [chat-title-status.md](workspace/public-docs/chat-title-status.md) | — |
| 仕組みを自分の環境向けに組み直す前に、設計理由・退けた代替案・失敗の型を知る | [design-rationale-and-failures.md](workspace/public-docs/design-rationale-and-failures.md)（個別文書に理由が無い項目も、まずここで一般原則を確認する） | — |
| 第三者のスキルを使うか判断する | [external-skills.md](workspace/public-docs/external-skills.md)（本体は同梱せず、名前と配布元リンクのみ。導入前に配布元でライセンスと最新版を確認する） | 配布元の道具 |

### 道具だけで足りる場面

| 場面 | 道具（`workspace/tools/`） |
|---|---|
| 個人が公開したモデル・コードを実行する前に点検する | `artifact_screen.py`（判定は人のレビューへ渡す証跡。手順は [artifact-screening](workspace/custom-skills/artifact-screening/SKILL.md)、考え方は AGENTS.md「安全性の入口と本番検証」） |
| 成果物を共有・収集する前に資格情報らしき箇所を洗い出す | `secret_prescan.py` |
| 許可リスト方式の収集で、漏れと古いコピーを見つける | `backup_coverage_check.py` |
| 2つの版の測定結果を集合で比べる | `version_compare_diff.py`、`profiles/example-benchmark.json` |
| 利用者にコマンド出力の貼り付けを頼む文面を点検する | `pbcopy_check.py` |
| 音声入力の依頼文で、疑問や仮説が断定の形で届いていないかを見る | `voice_intent_check.py` |
| 訂正済みの古い誤解が成果物やブリーフに戻っていないかを見る | `correction_check.py` |
| 英語の構造サマリに数値や指示の強さが混ざっていないかを見る | `summary_check.py` |
| 利用者向けの通知・リマインドの時刻の重なりを避ける | `reminder_schedule.py`（考え方は AGENTS.md「通知とリマインダの作法」） |
| 文書の冒頭に機械可読なメタデータを付ける | `okf.py`（考え方は AGENTS.md「文書の形式と鮮度」） |
| 公開ページの本文を取る | `fetch-fallback/fetch.py` |

## 適用の仕方

1. **突き合わせる。** 当たった材料を利用者の既存の指示・スキルと比べ、
   重複・衝突・不足に分ける。取り入れる候補は不足分だけにする。衝突は
   利用者の判断に回す。
2. **環境依存を読み替える。**
   - `<tools_dir>` はこのリポジトリの `workspace/tools/` を指す。
   - 「窓口」は、利用者と対話してほかのエージェントへ作業を委譲する役の
     エージェント。「本人」は利用者。「便」は1回の派遣・実行の単位。
     「settle」は台帳側で完了を確定させる処理。
   - モデル名（<strong-model>／<mid-model>／<light-model>）は役割の段（最上位／
     中位／最軽量）を表す。利用者が使えるモデルの同じ段に読み替える。
   - 閾値・回数・時間の数値は、持ち主の環境での目安である。利用者の環境で
     決め直す。
   - 文書が前提にする台帳・品質基準文書・訂正テーブル・判断の正本などは、
     利用者側で用意するものである。収集に実物は入っていない。
3. **着火を決める。** 取り入れるルールごとに、発動する場面と着火方式
   （機械チェック／様式への組み込み／場面トリガー／心得）を決める。
   考え方は [AGENTS.md](AGENTS.md)
   「ルールの追加と棚卸し」節にある。スキルとして入れるものは、
   description に発動場面を書く（下書きには場面ごとの参照先の
   「場面」列が使える）。
4. **案を出して承認を得る。** 案には、取り入れるもの、見送るものと理由、
   読み替えた環境依存を書く。

完了条件: 取り入れた項目のすべてに、出典の文書パスと着火方式が付いていて、
利用者の承認が取れていること。

## 取り入れ方の原則（重ね置き型）

取り入れは、相手（利用者）のファイルを書き換える形ではなく、
**重ね置き型**を既定にする。取り入れる材料は利用者の既存ファイルとは
別のディレクトリ（例：`harness/` のような専用置き場）に置き、
既存の指示ファイル側には「その置き場の文書を読む」ための
読み込み1行だけを足す。既存ファイルの中身は書き換えない。

- **戻し方**：合わなければ、足した読み込み1行を消すだけで
  導入前の状態に戻る。専用置き場は残しても効かず、消してもよい。
  ただし道具・スキルは例外で、重ね置きだけでは効かない：
  スキルは利用者のスキル置き場へ置いて初めて検出され、道具は
  `~/workspace/tools/` 等の前提パスや状態置き場（`~/hooks/state/`
  等）への書き込みを前提にするものがある。道具を入れる場合は
  パスの読み替えと副作用の置き場を利用者側で決め、戻すときは
  状態ファイルも一緒に片付ける。つまり部分導入でも、
  スキル／道具は「読み込み1行を消すだけ」では戻らない。
  戻すときは、置いたスキル・道具そのもの、登録したフック・
  定期ジョブ、状態ファイル、実値ファイル（`.env.local` 等）を
  導入記録と突き合わせて取り除き、導入前の動作に戻ったことを
  確かめる。
- **上書きしない**：同名の既存スキル・道具・節がある場合は
  上書きせず、名前を変えるか見送る。衝突は利用者の判断に回す。
- **dry-run を先に**：実際に置く前に、置くファイルの一覧、
  足す読み込み1行、必要な実値（[index.yaml](index.yaml) の
  部品ごとの必須一覧）を利用者に見せ、承認を得てから実施する。
- **参考資料・サポートなし**：この収集は参考材料であり、
  動作の保証やサポートはない。取り入れたものは利用者側の
  正本として扱い、更新や修正は利用者側で行う。
- **個人環境に特化した接続部品は収録していない**：特定の
  自宅環境・特定のサービスに結びついたブリッジ群と停止弁の
  実装は、導入者がほぼ再現できず構成の指紋だけが残るため
  収録していない。設計の考え方は
  [run-guardrails.md](workspace/public-docs/run-guardrails.md) と
  [design-rationale-and-failures.md](workspace/public-docs/design-rationale-and-failures.md)
  に残す。自分の環境で同種の仕組みが要る場合は、認証
  （トークンが空なら拒否する fail-closed を既定にする）や
  権限の境界を利用者側で設計し直してから作る。

## 導入手順（既存環境への取り入れ）

取り入れは「上書き」ではなく重ね置き型の「結合」で行い、
いつでも前の状態へ戻せる形にする。順序は次のとおり。

1. **バックアップを取る。** 変更する既存ファイル（指示ファイル、
   スキル置き場、設定、定期ジョブ定義）は、変更前に写しを残す。
   版管理下にあるものは変更前の状態をコミットしておく。写しの
   所在と日時を、導入の記録に書く。
2. **部品単位で選ぶ。** [index.yaml](index.yaml) の `components`
   （部品と依存関係、部品ごとの必須プレースホルダ・必須環境変数の
   自動生成一覧）と `catalog`（ファイル単位の所属部品）で、
   必要な部品だけを選ぶ。依存先の部品も一緒に選ぶか、依存を
   断つ読み替えをするか決める。全部入れる必要はない。
   `adoption: reference-only` の部品（収集器）は
   導入対象に選ばず、参考に読むだけにする。
3. **重ね置きで結合する。** 取り入れる材料は専用置き場に置き、
   既存の指示ファイルには読み込み1行だけを足す（既存の中身は
   書き換えない）。同じ話題の既存ルールと衝突する場合は、
   既存側を優先するか利用者に判断を仰ぐ。同名の既存物がある
   場合は上書きせず、名前を変えるか見送る。実施前に dry-run
   （置く一覧と足す1行の提示）で承認を得る。
4. **実値を埋める。** プレースホルダと環境変数は
   [index.yaml](index.yaml) の `placeholders` / `env_vars` と
   部品ごとの必須一覧で必須（`required: true`）と任意を確かめ、
   配備時にローカルの
   設定ファイルから埋め込む（道具は
   `workspace/tools/env_vault_localize.py`、見本は
   `workspace/tools/local-values.example.json`）。実値ファイルは
   公開ツリーの中に置かない。モデル段のプレースホルダは、
   委譲部品を使う場合に必須になる。
   部品単位の部分導入では `--only` を使う。`--only` は
   repo 相対パスの前方一致で、複数回指定でき、指定した
   配下だけを複製・置換する（例：
   `python3 workspace/tools/env_vault_localize.py --repo <repo> --out <out> --only workspace/tools/ --only workspace/public-docs/`）。
   出力先は空の別ディレクトリにし、公開ツリー自体は
   書き換えない。`required` に挙げたプレースホルダが
   複製した範囲（と `.env.local`）に残れば失敗として
   止まるので、部分導入でも実値の用意は省略できない。
   `--allow-unresolved` は配備前の確認用に限り、残存を
   警告に落として配備しない。
5. **使えない機能を確かめる。** 公開収録に入っていない私的側の
   機能は使えない（[index.yaml](index.yaml) の `private_canon`
   参照）。参照だけが残っている箇所は、代替を利用者側で用意
   するか、その機能なしで使う形に読み替える。代替が無いまま
   必須経路に組み込まない。
6. **動かして確かめる。** 入れた部品ごとに、実際に動かして
   効果を確認する。確認できなかったものは未確認として分ける。
7. **ロールバックする。** 合わなければ、1 の写しから既存
   ファイルを戻し、追加したファイル・節・登録を取り除く。
   版管理下なら変更前コミットへ戻す。文書の重ね置きは
   読み込み1行の削除で戻るが、スキル／道具は例外で、
   置いた実物・フック・定期ジョブ・状態ファイル・実値
   ファイルまで取り除かないと戻らない（「取り入れ方の
   原則」の戻し方を参照）。ロールバック後に、導入前と
   同じ動作に戻ったことを確かめる。

導入の記録には、選んだ部品、結合した箇所、埋めた実値の項目名
（値そのものは書かない）、バックアップの所在、ロールバック
手順を残す。

## 道具の動かし方

- `workspace/tools/` に置いたまま `python3 workspace/tools/<名前>.py` で
  呼ぶ。チェック系の一部は同じフォルダの `check_ledger.py` を読み込むので、
  1ファイルだけ別の場所へ写すと動かない。
- 使い方・終了コード・限界は、各ファイル冒頭の説明文に書いてある。チェック
  系の多くは、指摘なしで 0、指摘ありで 1 を返す。通過は正しさの保証では
  ないので、出力の「限界:」行を報告に含める。
- 標準ライブラリ以外が要るもの: `propernoun_check.py`（sudachipy）、
  `ux_composite.py`（Pillow）、`dataflow-kit/render_png.py`（Playwright）、
  `mathjax/`（Node.js と `npm install`）。未収録の内部依存:
  `jev.py`・`bridges/bridges.py` は資格情報サロゲート用モジュール
  `dynamic_credentials`（未収録。無い環境では bridges.py は無認証送信
  せず停止する。明示の許可環境変数でのみ例外）。
- 副作用: チェック系の一部は、実行のたびに `~/hooks/state/check-ledger.jsonl`
  へ実行証跡を1行追記する（置き場は環境変数 `CHECK_LEDGER_PATH` で変更可）。
- 設定が要るもの: `optimization_guard.py`（環境変数 `OPT_GUARD_HOME` /
  `OPT_GUARD_STATE` / `OPT_GUARD_TTL` / `OPT_GUARD_TODAY`）、
  `backup_coverage_check.py`（`--config`）、`okf.py`（対象は
  ワークスペース全体ではなく、`research/` と `your_files/`
  の文書ツリー＋個別指定ファイル（例：`tools/REGISTRY.md`）
  だけ。ランタイム／メモリ系が書式を管理するファイルは
  対象外で、README・index・log や名前に `prompt` を含む
  ファイルも除外する。基準ディレクトリは環境変数
  `OKF_WORKSPACE_ROOT` で変更可。`okf-excludes.example.txt`
  を `okf-excludes.txt` に写して使う。書き込む前に
  `python3 workspace/tools/okf.py apply --dry-run` で
  変更対象の一覧だけを出し、書き込みなしで確かめる。
  `apply` はフロントマター未付与のファイルにだけ前置し、
  既に付いているファイルは書き換えない。元の内容へ戻す
  バックアップ出力は無いので、適用前に写しを取る）、
  `correction_check.py`（訂正テーブル `--table`）、`fast_gate.py`
  （同梱の `fast_gate.json` がテスト分類のマニフェスト。使う環境の
  テストに合わせて書き換える）。
- 外部へ通信するもの: `citation_check.py`、`artifact_screen.py`、
  `fetch-fallback/fetch.py`、`jev.py`・`jev_cite.py`・`jev_t3.py`
  （判定モデル API）、`bridges/bridges.py`（接続先ブリッジ群）。

## 扱いに注意する材料

- [stubs/oracle.md](workspace/public-docs/stubs/oracle.md) は役割だけの
  スタブ。中身は利用者が自分で作る。作り方は
  [objective-function-card.md](workspace/public-docs/objective-function-card.md)
  にある。
- [ui-reference-techniques.md](workspace/public-docs/ui-reference-techniques.md)
  は回答用 UI の選定の作法だけを収める。実在の成功例から
  得た未検証の参考テクニックは検証待ちの材料として分離し、
  この収集には入れていない。
  [ai-human-judgment.md](workspace/public-docs/ai-human-judgment.md) は
  更新途中の仮説である。参考として扱う。
- [slide-quality-standard.md](workspace/public-docs/slide-quality-standard.md)
  は改善中である。構造の考え方は参考になるが、個別の決め事は
  確定した基準として扱わない。
- [generative-ui](workspace/custom-skills/generative-ui/SKILL.md) の
  部品選定は適性表を見て担当者が直接行う（判定モデルへの
  問い合わせ往復は使わない）。候補の型と選定基準は
  workspace/ui-catalog/catalog.md に残すが、HTML
  テンプレート本体と描画スクリプト（`ui_render.py`）は
  権利帰属が未確定の転記物を含むため収録していない。
  描画は、仕様（spec）から HTML 断片を決定的に生成する
  設計として [ui-render.md](workspace/public-docs/ui-render.md)
  を読み、利用者側で書き直して用意する。転記物について
  独占的な権利は主張しない。
- 第三者のスキルは本体を同梱せず、名前と配布元リンクだけを
  [external-skills.md](workspace/public-docs/external-skills.md)
  に残す。dataflow-kit の一部と mathjax は同梱しており、
  写すときは同梱のライセンスファイルも一緒に写す。一覧は
  README.md の「ライセンス」節にある。

## このガイドの鮮度（日付なしの読み方）

この収集は日付を載せない方針のため、文書ごとの新旧・
最終確認時点は日付からは読めない。伏せ字化された
日付らしい文字列が残っていても、それは鮮度の情報では
ない。代わりに、状態と前提の失効条件で読む。

- 文書のフロントマターや index.yaml に `lifecycle`
  （`active`＝現行／`trial`＝試行中／`superseded`＝
  後継に置き換え済み／`frozen`＝凍結）があれば、それを
  状態の表示として読む。表示が無い文書は「状態未表示」
  であって、現行である保証ではない。
- `revisit_when`（前提失効条件）があれば、「その条件が
  成立したらこの記述は見直し・不要になる」という
  条件ベースの鮮度として読む。例：基盤の標準機能が
  同じ働きを内蔵したら回避策は不要になる、といった形。
  自分の環境で条件が既に成立していないかを先に確かめる。
- `durability`（`principle`＝長寿命の設計原理／
  `workaround`＝腐敗しやすい現行回避策）の区別があれば、
  更新が止まった場合に後者から疑う。区別が無い場合は、
  具体的な道具名・経路・数値に寄った記述ほど回避策として
  扱い、実物で確かめてから取り入れる。
- index.yaml に検証済み外部依存の版（`verified_against`
  等）があれば、自分の環境の版との乖離で陳腐化を判別
  する。無ければ、外部依存の現行仕様は未確認として扱う。
- 矛盾する記述があれば、実コードと index.yaml を正とし、
  古い側の記述は廃止済みの可能性があるものとして扱う。
  廃止したはずの機能名・道具名が残っている文書は、
  その部分を現行仕様として取り入れない。

収集は更新され続けるため、表のパスが実在するかを確かめてから使う。
実在しないパスや表に無い材料は、[index.yaml](index.yaml) の
カタログ（収集のたびに実ツリーから生成される）を正とする。

## 場面表に無い収録物（所在だけ）

場面表は入口であり全量ではない。以下は表に無いが収録済みの
もので、要否は index.yaml の catalog で確かめる。

- スキル: cloudflare-cf、exact_surface_route_verification、
  ledger-recording、subject-first-design、
  tool-shelf-auto-register（各 workspace/custom-skills/ 配下）
- 道具: check_shared_rules_sync.py、cron_breaker.py、jev.py、
  jev_cite.py、jev_t3.py と test_*.py 群（workspace/tools/）
- 委譲クライアント: bridges.py、t3check.py、checkpoint_watch.py、
  ci_wait.py、ci_terminal_ack.py、handoff_stage.py、
  retry_dispatch.py、stage_ledger.py、t3_closeout.py、
  verify_record.py（workspace/tools/bridges/）
- 設計理由と失敗談（design-rationale-and-failures.md）と
  外部スキル一覧（external-skills.md）は場面表に掲載済み
  （workspace/public-docs/）


## 収集器と第三者ライセンスの注意（公開コピー）

- collector（`workspace/tools/env_vault_sync.py`）は
  reference-only で、そのまま導入・実行する部品ではない。
  公開コピーには私的登録簿・置換キーが含まれず、コメントも
  除去されている。仕組みを読むための参考として扱う。
- 第三者のスキルは本体を同梱せず、名前と配布元リンクだけを
  external-skills.md に残す。同梱している第三者材料
  （dataflow-kit の一部、mathjax）を写すときは、同梱の
  ライセンスファイルも一緒に写す。
- 日付は意図的に載せていないため、鮮度は index.yaml の
  freshness（lifecycle / verified_against / revisit_when）で
  読む。lifecycle が active 以外の部品は現行設計として扱わず、
  verified_against と手元の依存バージョンが大きくずれている
  部品は陳腐化している可能性があるものとして扱う。文書同士が
  矛盾する場合は実コードと index.yaml を正とし、古い側の記述は
  廃止済みの可能性があるものとして扱う。
