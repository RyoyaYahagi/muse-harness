---
name: cloudflare-cf
description: Cloudflare の操作（Workers・D1・マイグレーション等）を新しい CLI `cf` で行うときの手順。D1 マイグレーションの list/apply/検証の型を含む。
---

# Cloudflare cf CLI

Cloudflare の操作は、旧来の wrangler ではなく新しい CLI `cf` で行う
ときの手順。認証情報・DB の ID・プロジェクト名は環境ごとに異なるため、
ここには書かず、作業時に設定ファイルや環境変数から読む。

## 前提

- `cf` は npm グローバル導入（`cf@latest`）。未導入なら
  `npm install --global cf@latest`。
- 作業前に `cf auth whoami` が `authenticated: true` /
  `tokenValid: true` を返すことを確認する。認証が切れていたら
  `cf auth login`（対話式ブラウザ認証）はアカウント所有者の操作で、
  エージェントが代行しない。
- 非対話シェルでは node が PATH に無いことがある。バージョン管理
  ツール（nvm 等）を使っている環境では、先に node の bin を PATH へ
  通す。

## D1 マイグレーション

- マイグレーション置き場はリポジトリ内の番号付き `.sql` の
  ディレクトリ。設定ファイル（`cloudflare.config.ts` 等）が `cf`
  パッケージを import する構成では、そのディレクトリで
  `npm install --no-save cf@latest` してから実行する
  （グローバル導入だけでは解決できない）。
- 手順（作業コピー上で行い、共有チェックアウトは触らない）:
  1. マイグレーションのあるディレクトリへ移動する
  2. 未適用の確認: `cf d1 migrations list <DBのID> -m production`
     （`[]` なら未適用なし）。DB の ID や名前を環境変数で渡す
     設定なら、設定ファイルが読む変数名に合わせて渡す
  3. 適用対象の SQL 全文を読み、想定外の破壊的操作が無いか確認する
  4. 適用: `cf d1 migrations apply <DBのID> -m production`
  5. 検証: list が空に戻ること＋ `cf d1 query <DBのID> --sql "..."`
     で対象オブジェクトの実在を確認する
- `cf d1 migrations list/apply` の対象指定は DB 名ではなく
  **DB の ID（UUID）**。名前を渡すとエラーになる。
- `cf d1 query` の SQL 指定は `--sql`（`--command` は無い）。
- PR ブランチにしか無いマイグレーションは、そのブランチから .sql を
  作業コピーの migrations/ に取り込んでから list/apply する。

## 注意

- 本番への適用は不可逆に近い操作。適用前に list で未適用が
  想定どおりかと SQL 全文の確認を必須とする。
- Worker のデプロイ経路（CI 連携の自動デプロイ等）と、この CLI で
  行う D1 等のデータ側操作は分けて考える。どちらが正経路かは
  プロジェクトの設定で確認する。
