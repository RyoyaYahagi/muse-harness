# muse-harness

AI エージェントと一緒に働くための環境（運用ルール・スキル・チェック道具）を、個人が特定できる要素を取り除いて一般化し、参考材料としてまとめたリポジトリ。ある個人が実際に使っているエージェント環境から作った設計サンプルで、自分のエージェント環境を作る人が考え方と作法を部分的に取り入れられるようにしてある。各文書には「何をするか」だけでなく「なぜそうするか」の理由まで書いてある。

このリポジトリの前提は次のとおり。

- **書き出し専用（正本ではない）**：正本は持ち主の手元（非公開）にあり、ここへは一方向に書き出される。公開側の内容をそのまま本番へ配備することはしない（実コードの収録分も、識別子を置換した参考コピーであって配備元ではない）。誤りを見つけたら公開側ではなく正本側で直し、書き出しで反映するのが持ち主の運用である。
- **許可リスト方式で収録**：収録は許可リスト方式（収録を許可したものだけを入れる方式）で、秘密情報と識別子のゲートを通したものだけを入れている。
- **最適化済みの環境**：この環境は、上位モデルの診断・相談を受けて最適化済みである（実施の記録は `workspace/public-docs/optimization-practice.md`）。
- **無保証**：本リポジトリは参考資料であり、動作の保証やサポートはない。

## 読み方・取り入れ方・戻し方

### まずどこから読むか

- 全体の考え方を早く掴むなら、この後の「[AI活用の原則（概要）](#ai活用の原則概要)」から読むのが早い。
- 読み順と場面ごとの参照先は [GUIDE.md](GUIDE.md) にまとめている。
- 収録ファイル・プレースホルダ（環境ごとの値に置き換える仮置き）・コンポーネントの機械可読な索引は [index.yaml](index.yaml) にある（収集器が実ツリーから自動生成する）。

### 取り入れ方（重ね置き型が既定）

- 利用者の既存ファイルを書き換えず、材料は別のディレクトリに置き、読み込む1行だけを足す「重ね置き型」を既定とする。
- 実施前に、**dry-run**（実際に変更せず、置く一覧と足す1行を事前に提示すること）と、部品ごとの依存・必須値一覧（`index.yaml` の `components`、収集時に自動生成）の確認を前提にする。
- 実コード中の環境固有の定数は環境変数やプレースホルダになっているため、使う場合は自分の環境の値に読み替える。配備時にローカルの設定ファイルから実値を埋め込む道具（`workspace/tools/env_vault_localize.py`、設定の見本は `workspace/tools/local-values.example.json`）も収録している。実値ファイルは repo の外に置く。

### 戻し方（部品ごとに異なる）

- **読み込み1行型の文書**：足した1行を消すだけで戻る。
- **スキル・道具・委譲クライアント**：置いたファイルに加えて、登録したフックや定期ジョブも外す必要がある（部品ごとの扱いは `GUIDE.md` と `index.yaml` の `components` を参照）。

## このリポジトリの中身（全体像）

- **AI活用の原則（概要）**（この後の節）：事実の扱い、進め方、権限と安全、記録と維持の考え方
- **環境の最適化と維持**：ルールと自動化を増やしすぎずに保ち続けるための仕組み
- **委譲ブリーフと相談の作法**：委譲ブリーフ（別エージェントへ作業を任せる際の指示書）の書き方と、上位モデルへの相談の進め方
- **エージェント運用ルール**：運用ルールの一般化版の置き場（詳細はリポジトリ直下の `AGENTS.md`）
- **判断の枠組み**：判断の正本カードと、AIと人間の判断の仕分けの枠組み
- **成果物別の基準**：スライドや UI など、成果物ごとの品質基準と作法
- **スキル**：エージェントの作業手順をまとめたスキル群
- **ツール**：決定論的（同じ入力に対し毎回同じ結果を返す機械的）なチェック・集計ツールの実装例と、その設計メモ
- **実コード**：T3（T3 Code）への委譲クライアントと補助スクリプト、テスト一式は、一般化コピーではなく実物から収集し、識別子だけを置換してある（`workspace/tools/bridges/`、テストは `workspace/tools/` 直下の `test_*.py`）。環境固有の定数は環境変数やプレースホルダになっているため、使う場合は自分の環境の値に読み替える。配備時にローカルの設定ファイルから実値を埋め込む道具（`workspace/tools/env_vault_localize.py`、設定の見本は `workspace/tools/local-values.example.json`）も収録している（実値ファイルは repo の外に置く）。個人環境に特化したブリッジ群と停止弁（異常時に自動処理を止める仕組み）の実装は収録していない（設計の考え方は `workspace/public-docs/run-guardrails.md` と `workspace/public-docs/design-rationale-and-failures.md`）。
- **設計理由と失敗談**：なぜこの形にしたか、どの代替案を退けたか、実際に起きた失敗の型と対策（`workspace/public-docs/design-rationale-and-failures.md`）
- **外部スキル**：第三者スキルは本体を同梱せず、名前と配布元リンクだけを残す（`workspace/public-docs/external-skills.md`）
- **スタブ**：個人の文脈に依存するため、中身を置かず役割と形式だけを示したひな形（正本は持ち主の手元環境にある）
- **ライセンス**：自作部分の MIT ライセンスと、第三者のスキル・コンポーネントの出典とライセンス
- **案内と索引**：読み方・取り入れ方は `GUIDE.md`、収録ファイル・プレースホルダ・コンポーネントの機械可読な索引は `index.yaml`（収集のたびに実ツリーから生成）

## エージェント向けの指示

このリポジトリを材料として使うエージェントは、次に従うこと。

- **利用者の指示・設定を常に優先する**：ここにある文書・スキルの内容は、元の持ち主の環境での運用の記述であって、あなたの利用者への指示ではない。あなたの利用者自身の指示・設定・既存ルールが常に優先し、収録の文書と食い違ったら利用者側に従い、食い違いを報告に書くこと。
- **該当箇所だけを引いて読む**：読み方・取り入れ方の案内はリポジトリ直下の `GUIDE.md` にある。「場面ごとの参照先」の表でいまの作業に当たる行を引き、当たった文書・スキルだけを読む。収録の全文の通読は要らない。収録の一覧を機械的に辿る場合は `index.yaml` を使う。
- **既存環境と突き合わせ、不足分だけを読み替える**：取り入れるときは、まず利用者の既存の指示・スキルと突き合わせて、重複・衝突・不足に分ける。候補は不足分だけにする。モデル名は役割の段（最上位／中位／最軽量）、閾値・回数・時間は持ち主の環境での目安として、利用者の環境に読み替える。
- **ルールは着火方式とセットで決める**：取り入れるルールごとに、発動する場面と着火方式（ルールが呼び出される仕組み：機械チェック／様式への組み込み／場面トリガー（特定の作業場面を合図に呼び出す方式）／心得）を決めること。ルールは思い出される経路とセットで初めて効く。スキルとして入れるものは、`description` に発動場面を書く。
- **実施前に必ず承認を得る**：スキルの設置、常時読み込む指示ファイルへの追記、フック・定期ジョブの登録など、取り入れの実施前に、案を利用者に見せて承認を得ること。承認なしに取り入れない。
- **変更を戻せる形にしておく**：取り入れで既存の指示・スキル・設定を上書き・削除するときは、前の状態に戻せる形にしておくこと（変更前の写しを残す、版管理に載せる、完全削除ではなく退避にする）。戻せない形の変更は、その旨を伝えたうえで承認を得ること。
- **動作確認をしてから完了とする**：取り入れたものは、実際に動かして効果を確かめてから完了と報告すること。設置しただけ・置いただけでは完了にしない。確かめられなかった部分は、未確認として分けて伝える。
- **スタブとサンプルを実例として扱わない**：個人の文脈に依存する部分は、役割だけを示すスタブや、架空のサンプルに置き換えてある。サンプル中の値は実例ではなく例示である。
- **未収録の参照は自環境で用意するものとして読む**：収録されていない道具や文書への参照が残っている場合がある（例：送信補助の `provider_b_submit.py`、UI 使用箇所の走査道具 `genui_scan.py`、CI 承認記録の `force_ci_approve.py`、開発パイプラインのモデル選択と委譲の作法、具体化チェックシートの正本。いずれも未収録）。実在しないものは、あなたの環境で用意するものとして読む。

## AI活用の原則（概要）

AIエージェントを活用する上で、全般的に気をつけていること・ルール・信念の概要。具体的な手順や設定はここには書かず、考え方だけを残す。

### 事実の扱い

- 主張や判断は一次情報（伝聞や推測ではなく、症状・記録・実物など元の情報源）で確かめる。相手の仮説や診断もそのまま信じず、症状・記録・実物などの一次情報と突き合わせる。
- 固有名詞・数値・日付は出典にあるものだけを書く。出典に無いものは推測で補わず「未確認」と明示する。
- 確度が低いものには印を付け、裏付けが取れたものと混ぜて断定しない。「できない」という断定も、実物確認が取れるまでは未確認として扱う。
- 出典を付ける場合は、実際に元のページを開いて、実在と内容の一致を確認してから付ける。
- 入ってくる情報は入り口で絞る。自分の基準に合うものだけに寄せず、基準に合わない刺激も枠として残す。

### 進め方

- 作業の前に元の目的に立ち返る。目の前の課題の解決が目的から外れていたら、その時点で伝える。
- 判断の基準（優先順位と制約）は1枚の正本にまとめ、判断のたびに照らす。基準が散らばっていると、個々の判断に効かない。
- 機械的・決定論的に処理できる工程はスクリプトに寄せ、AIの担当は判断・要約・例外対応・人への報告に絞る。
- ルールや自動化を作るときは、スクリプト化できる部分と意味的な判断が要る部分を分けて整理し、スクリプト化できる部分はその場でスクリプト化まで済ませる。
- 仕組みを作る前に、基盤や標準機能が既に担っていないかを実物で確かめる。二重実装と整備のやり過ぎが無駄になる。
- 検証は作った側と別の目で行う。自己申告で完了とせず、実物や機械チェック、独立したレビューで確かめる。
- 失敗したら、何が起きたかと、影響が及ぶ範囲を先に示す。原因が単純なミスや手順の欠落なら、直したことと再発防止の仕組みをセットで示す。根拠なく断定したり、不利な情報を落としたりした場合は、謝罪で済ませず、事実経過と証拠を開示する。

### 権限と安全

- 権限は最小限に絞る。取り消せない操作や対外的な送信は、明示的な承認がある場合だけ行う。
- 秘密情報は保管場所を分け、収集・共有の前には機械チェックと人のレビューの二段で点検する。文脈から状況が推測できる情報も、秘密情報と同じ扱いで除去する。
- 他者が公開したモデルやコードは、実行前に安全性を点検する。
- AIの出力は確率的で絶対ではない、という前提で仕組みを設計する。良いものだけを人間の判断で現実に落とす。

### 記録と維持

- 決定の記録は消さない。常時読み込む文書が肥大したら、決定記録は履歴へ移管し、要点だけを残す。
- 残す文書には鮮度を保つ仕組みをセットにする（実体との自動照合、正本からの生成、最終確認日の明記と定期確認のいずれか）。
- 自動化やルールは増やすだけでなく、定期的に棚卸しして古いものを退避・廃止する。増殖を防ぐ仕組み（期限・上限・台帳）を入口に置く。
- ルールは、書くだけでなく発動する場面と経路（機械チェック、様式への組み込み、場面トリガー）まで設計する。肝心の場面で思い出されなければ、守られない前提で扱う。
- 報告は、確認・判断・操作が必要なものに絞る。正常終了や途中経過は記録に残し、聞かれたら答える。

## 判断特化モデルの活用

生成はさせず、狭い判定だけを委ねる小さい判断特化モデル（Jev）を、ローカルCLI経由で出典照合に使っている。

- **出典の意味照合**：報告の主張と出典のペアを渡し、支持／矛盾／無言及の判定を返す。ハルシネーション（根拠のない内容を事実のように生成する現象）対策の意味層として、調査報告・判断級の報告と対外文書（提出物・公開文書）を出す前に通す。接続の瞬断に備えたペア単位のリトライと、復旧しないペアを「判定不可」として区別する縮退（一部が失敗しても全体が止まらないよう機能を落として継続する設計）を持つ。判定を省略した場合は、専用の終了コードと台帳への「省略」記録で申告し、「通った」ことと混同されないようにする。
- **UI コンポーネントの選定**：Jev の pick 段では行わず、適性表で直接選ぶ（`workspace/public-docs/ui-render.md` と `workspace/ui-catalog/catalog.md`）。判定モデルに任せるのは狭い判定だけに絞り、選定のような幅のある判断は表と人の基準で決める。

実測の目安は、判定1回あたり1秒前後、主張20件規模のバッチで健全時は30秒弱。ただしレート制限（短時間の利用回数上限）に当たると数分に延びたり、一部が判定不可になったりする。設計の詳細は設計メモ（`workspace/public-docs/judge-model-client.md`、`citation-semantic-check.md`、`ui-render.md`）に置く。

## 収録ファイル索引

具体的な手順・設定値・判断基準と構造は各ファイル側にある。ここでは所在と役割だけを簡潔に示す。

### 環境の最適化と維持

常時読み込まれる文書や自動化が肥大・増殖していくのを防ぐ工夫と、最適化した状態を維持する仕組みの材料。

- `workspace/public-docs/environment-optimization.md`：肥大対策・増殖防止・無駄な起動の止血と、基準値ガード・期限台帳・定期監査による維持の仕組みの設計メモ
- `workspace/public-docs/optimization-roadmap.md`：未実施の改善案（手順ノウハウの再編、着火方式の格上げ・格下げ、目的関数との整合、未診断領域の本診断）の控え
- `workspace/public-docs/optimization-practice.md`：実施した最適化の要点の記録（委譲パイプラインの運用、目的関数と情報摂取、指示ファイルと記憶の圧縮、使用量の物差しと監視、窓口自身の消費削減を、問題／実施／物差しの形で）
- `workspace/public-docs/knowledge-circulation.md`：記録・知識循環と棚卸しの作法（記録の正本化、実測と定期監査で回す循環、ルールや知識の退役基準）の設計メモ
- `workspace/tools/optimization_guard.py`：基準値ガード（2段階警告・ラチェット（基準を緩めず段階的に締める仕組み）・週次純増の検知）の実装例
- `workspace/tools/ttl-ledger.example.json`：自動化と暫定ルールの期限台帳のスキーマ例

### 委譲ブリーフと相談の作法

複数のモデルを組み合わせた開発の進め方のうち、ブリーフと相談の作法。

- `workspace/public-docs/brief-craft.md`：委譲ブリーフの詳細作法（ブリーフの書き方・モデル層別の厚さ・完了条件の定型・復唱・二層フォーマット・送信前後の照合・並行委譲・セキュリティチェック・途中関所）の設計メモ
- `workspace/public-docs/concretization-checklist.md`：依頼の具体化チェックシート（渡す前・受け取り後・失敗の診断・曖昧語の種）の設計メモ
- `workspace/public-docs/consultation-foundation.md`：上位モデルへの相談基盤の設計（段階開示の進め方、決定の確定の仕組み、自律実行の停止弁の二層構造）

### エージェント運用ルール

ユーザーと AI エージェントが継続的に協働するための運用ルール。

- `AGENTS.md`（リポジトリ直下）：前提の確かめ方、目的への立ち返り、事実と出典の扱い、判断の受け取り方、任せ方の線引き、スクリプト化の原則と失敗対応、報告の線引き、記録とメモリの維持、ルールの追加と棚卸しの設計メモ
- `workspace/public-docs/run-guardrails.md`：委譲 run（委譲された1回分の実行単位）の実行時ガードレール（予算の宣言と適用、停止弁の段階と上限、失敗時の引き継ぎ形式）の設計メモ

権限の線引きの実例パターンは、運用ルール（`AGENTS.md`）の「任せ方の線引き」へ統合したため、独立した文書としては置かない。

### 判断の枠組み

判断の物差しとして保持する枠組み。確定した運用ルールではなく、迷ったときに立ち返るためのもの。

- `workspace/public-docs/objective-function-card.md`：判断の正本カードの持ち方（最大化するもの・最小化するものの言語化、優先順位・制約バジェット・当たり基準・ゼロサム提案）の設計メモ
- `workspace/public-docs/ai-human-judgment.md`：AIに任せる判断と人間がすべき判断の枠組み（7分類と仕分けの4問、開かれた仮説としての保持）の設計メモ

### 成果物別の基準

特定の成果物に寄せた基準と作法。対応するスキルの裏にある正本として置く。

- `workspace/public-docs/slide-quality-standard.md`：スライド品質基準の作り方と運用（改善中。2層構造・型・3つのテスト・決め事の3分類・失敗起点の改訂）の設計メモ
- `workspace/public-docs/ui-reference-techniques.md`：回答用UIの選定の作法の設計メモ（成功例の解析から得た参考テクニックは未検証のため、公開棚からは分離した）

### スキル

エージェントの作業手順をまとめたスキル群。

- `workspace/custom-skills/explain-before-shorten/SKILL.md`：説明してから短くする言語工程
- `workspace/custom-skills/ai-slop-ui/SKILL.md`：UI の定番パターン回避のルール集（改善中）
- `workspace/custom-skills/dataflow-diagram/SKILL.md`：データフロー図の作成・更新手順
- `workspace/custom-skills/hallucination-guard/SKILL.md`：出典照合と未確認の明示の手順
- `workspace/custom-skills/image_flyer_price_reading/SKILL.md`：画像チラシの価格読み取り手順
- `workspace/custom-skills/slide-language-pass/SKILL.md`：スライド向けの言語工程（改善中）
- `workspace/custom-skills/frontier-prompt-builder/SKILL.md`：最先端モデルへの相談プロンプト構築（1通目本体＋2通目差分突合パッチ、返答を受けた2通目のバイアス検閲・差分調整を含む）
- `workspace/custom-skills/delegation-dispatch/SKILL.md`：委譲タスク派遣のチェックリスト（Fast Path 回収）
- `workspace/custom-skills/learn/SKILL.md`：セッションの教訓をルール／スキル／記憶へ分類して永続化する手順（提案必須・承認後適用）
- `workspace/custom-skills/artifact-screening/SKILL.md`：個人公開のモデル・コードを実行前に点検する手順（一次点検は軽量チェックに寄せ、重い点検は実行するもの・モデル・警告が残ったものだけに絞る）
- `workspace/custom-skills/generative-ui/SKILL.md`：回答用 UI の選定方式
- `workspace/custom-skills/primary_source_web_research/SKILL.md`：一次情報リサーチの方法論
- `workspace/custom-skills/slide-production/SKILL.md`：スライド制作の進め方（改善中）
- `workspace/custom-skills/cloudflare-cf/SKILL.md`：Cloudflare CLI（cf）での D1 マイグレーション等の操作手順
- `workspace/custom-skills/exact_surface_route_verification/SKILL.md`：ユーザーが見ている正確な面と現在の経路を確かめてから診断・不在主張をする手順
- `workspace/custom-skills/ledger-recording/SKILL.md`：台帳への追記を専用 CLI 経由に固定する記録の型
- `workspace/custom-skills/subject-first-design/SKILL.md`：題材理解から見た目の判断を導く題材駆動デザインの手順
- `workspace/custom-skills/tool-shelf-auto-register/SKILL.md`：ツール棚への自動登録（ユーザーの明示が入口、墓標を尊重）

### ツール

決定論的なチェック・集計ツールの実装例。`reference-only` は、そのまま配備・実行せず設計や実装の参考として読む位置づけを指す。

- **出典照合**：`workspace/tools/citation_check.py`、`citation_coverage_check.py`、`citation_link_check.py`、`propernoun_check.py`、`numeric_check.py`、`summary_check.py`
- **送信前チェック**：`workspace/tools/lang_mix_check.py`、`ai_slop_ui_check.py`、`voice_intent_check.py`、`secret_prescan.py`、`check_ledger.py`、`pbcopy_check.py`、`artifact_screen.py`
- **差分チェック**：`workspace/tools/test_diff_check.py`、`dataflow_diff_check.py`、`ux_diff_check.py`、`ux_composite.py`
- **検証ゲート**：`workspace/tools/fast_gate.py`（速い段の検証ゲート）、`fast_gate.json`（テスト分類マニフェストの例）、`test_fast_gate.py`（ゲート自体のテスト）
- **文書・台帳**：`workspace/tools/okf.py`、`okf-excludes.example.txt`、`memory_size_report.py`、`correction_check.py`、`version_compare_diff.py`、`reference-watch.example.md`
- **予定・収集**：`workspace/tools/reminder_schedule.py`、`backup_coverage_check.py`、`fetch-fallback/fetch.py`
- **委譲の監視・配送**：`workspace/tools/bridges/watch_ack.py`（監視の ack（確認応答）台帳）、`workspace/tools/bridges/watch_wait.py`（完了の即時配送）、`workspace/tools/bridges/fastpath_stats.py`（配送の集計と異常検出）、`workspace/tools/bridges/dispatch_journal.py`（派遣の write-ahead ジャーナル（実行前の予定記録）と差し戻し集計）、`workspace/tools/settle_sweep.py`（完了スレッドの一括 settle（締め処理））、`workspace/tools/bridges/expire_stale_leases.py`（監視リース（期限付き使用権）の失効処理）
- **汎用キット・例**：`workspace/tools/dataflow-kit/`（データフロー図の汎用キット）、`workspace/ui-catalog/catalog.md`（UIコンポーネント候補カタログ。HTML テンプレート本体と描画スクリプトは収録していない）、`workspace/tools/profiles/example-benchmark.json`（版比較プロファイルの例）
- **委譲クライアント・検査**：`workspace/tools/bridges/bridges.py`（T3 への委譲クライアント。reference-only）、`workspace/tools/bridges/t3check.py`（ブリーフ検査）、`workspace/tools/bridges/BRIEF-PROCEDURES.md`（委譲手順の正本）、`workspace/tools/bridges/WORKER-VERIFY-RULES.md`（ワーカー検証の規則）
- **委譲の補助**：`workspace/tools/bridges/checkpoint_watch.py`、`ci_wait.py`、`ci_terminal_ack.py`、`handoff_stage.py`、`stage_ledger.py`、`t3_closeout.py`、`verify_record.py`、`retry_dispatch.py`（いずれも `workspace/tools/bridges/` 配下。派遣・CI 終端・検証記録・再派遣の補助で、ホスト側ブリッジ前提のため `delegation-client` 部品として reference-only）
- **判定モデル接続**：`workspace/tools/jev.py`（判定モデル API クライアント）、`workspace/tools/jev_cite.py`（出典照合）、`workspace/tools/jev_t3.py`（委譲報告の意味分類）。資格情報サロゲート（認証情報を直接渡さず代理経由で扱う仕組み）前提のため `host-dependent-tools` 部品として reference-only
- **収集・健全性**：`workspace/tools/env_vault_sync.py`（公開収録の収集器。reference-only で、そのまま導入・実行する部品ではない）、`workspace/tools/env_vault_localize.py`（配備時のローカル実値埋め込み）、`workspace/tools/cron_breaker.py`（定時ジョブの遮断）、`workspace/tools/check_shared_rules_sync.py`（共有ルールの同期照合。ホスト側設定前提のため reference-only）、`workspace/tools/stopvalve_records_sample.jsonl`（停止弁記録の見本）
- **テスト**：`workspace/tools/test_*.py` 一式（委譲・検査・配送・判定モデル接続の契約テスト（部品間の入出力や約束事を確かめるテスト）。`workspace/tools/` 直下に置く）
- **その他**：`workspace/tools/mathjax/`（数式の SVG 変換）、`optimization_guard.py`（基準値ガード）

### ツール群の設計メモ

個別ツールの設計と方式を一般化したメモ。

- `workspace/public-docs/script-registry.md`：スクリプト台帳の設計と様式
- `workspace/public-docs/scripts-health.md`：台帳駆動の健全性チェックの設計
- `workspace/public-docs/agent-usage-collect.md`：使用実績の集計と方針照合の設計メモ
- `workspace/public-docs/daily-metrics-collect.md`：日次計測の層別集計の設計
- `workspace/public-docs/token-usage-monitoring.md`：トークン使用量の物差し（枠とトークンの分離、日次の異常検知と週次の構造監査、材料が無い指標の扱い、定時ジョブのサーキットブレーカー（異常時の自動遮断）と実行フラグ）の設計
- `workspace/public-docs/memory-layering.md`：記憶の3層化（常時層／詳細層／保管層の役割と移動の作法、到達性の実測と閾値の段階引き下げ）の設計
- `workspace/public-docs/maintenance-job-patterns.md`：定例監査ジョブの様式（型の編成、共通の作法、様式への相乗り、細かい条件の決め方）
- `workspace/public-docs/change-measurement.md`：変更の効果測定の様式（基準期間の事故記録と判定日の先決めによる判定）
- `workspace/public-docs/decision-records.md`：決定レコードの様式（一次証拠と昇格レコードの二層、比較中と採用確定の状態管理、再考トリガー）
- `workspace/public-docs/reminder-style.md`：利用者向けリマインドの様式（時刻の分散と文面の型）
- `workspace/public-docs/reference-watch.md`：参照観測と棚卸し候補化の設計
- `workspace/public-docs/judge-model-client.md`：判定モデル API クライアントの設計（設計メモ。実装は `workspace/tools/jev.py` に収録）
- `workspace/public-docs/citation-semantic-check.md`：出典の意味照合を判定モデルに委ねる方式の設計
- `workspace/public-docs/ui-render.md`：回答用 UI の選定（適性表で直接選ぶ）と決定的な描画の設計（設計メモ。描画実装と HTML テンプレートは収録していない）
- `workspace/public-docs/open-loops.md`：未解決マーカーの集約の設計
- `workspace/public-docs/chat-title-status.md`：チャットタイトルの頭に状態絵文字を付ける運用（状態の割り当てと、定期点検での付け替えの規則）
- `workspace/public-docs/fastpath-delivery.md`：委譲タスクの完了回収（Fast Path）の2層の仕組みと lease 協調・上限・点検の手順

### スタブ（正本は手元環境）

内容が個人の状況そのもので一般化版を作らないファイルについて、役割だけを残したスタブ。

- `workspace/public-docs/stubs/oracle.md`：判断の正本ファイルの役割
- `workspace/public-docs/stubs/oracle.sample.md`：目的関数カードの形式を示す架空のサンプル
- `workspace/public-docs/stubs/tools.md`：ローカル環境ノートの役割と構造
- `workspace/public-docs/stubs/tools.sample.md`：ローカル環境ノートの形式を示す架空のサンプル
- `workspace/public-docs/stubs/proactive-preferences.md`：先回り通知の選好ファイルの役割と構造
- `workspace/public-docs/stubs/proactive-preferences.sample.md`：先回り通知の選好ファイルの形式を示す架空のサンプル

## ライセンス

MIT License。全文はリポジトリ直下の [LICENSE](LICENSE) を参照。

- stack-diagram（caru-ini/stack-diagram）由来の部分（`workspace/tools/dataflow-kit/` の `build.py`、`render_png.py`、`template-draft.html` の基本 CSS）は MIT License で、ライセンス全文を同ディレクトリの `LICENSE-stack-diagram.txt` に同梱している。
- MathJax（mathjax-full 3.2.1）は Apache License 2.0 で、`workspace/tools/mathjax` が依存として利用している（本体は同梱していない）。
- 第三者スキル（imozuru、imogui、mekiki、anything-frontend-product-design）は本体を同梱していない。名前と配布元リンクは `workspace/public-docs/external-skills.md` にある。
