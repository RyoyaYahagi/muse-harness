---
type: reference
title: ワーカー向け GitHub 検証ルール
description: 監視ワーカーが GitHub の検証（CI・PR・コメント）を行うときの共通手順。確認は1回だけ行い、結果を台帳に残して使い回す。
tags:
  - pipeline
  - github
timestamp: 2000-01-01
---

## GitHub 検証の共通ルール（監視ワーカー向け）

1. 検証の前に、同じ head に対する記録が無いか必ず確認する：
   `python3 ~/workspace/tools/bridges/verify_record.py get <owner> <repo> <pr> <head> <kind>`
   CI（kind=ci）の記録が同じ head であれば再確認しない。head が変わらない限り CI の結果は変わらない。
2. 検証したら結果を記録する：
   `python3 ~/workspace/tools/bridges/verify_record.py put <owner> <repo> <pr> <head> <kind> <result> <source>`
   あわせて PIPELINE.md にも1行残す。
3. `ci_wait.py` は使わない（2000-01-01、VM側GitHubコネクタ不使用決定により廃止・アーカイブ扱い）。監視ワーカーの担当は PR 番号と head を窓口へ報告するところまで。窓口は Host 側ポーラーが `gh pr checks` で取得した CI 状態を `~/workspace/tools/bridges/bridges.py ci status`（ci bridge）で読み、ci-terminal-watch の終端通知または必要時の Host 側 gh 確認で対象 head の完了を確かめてから、結果を台帳と PIPELINE.md へ記録する。旧 `ci-wait-*.lock` が残っていたら ci_wait を再起動せず、現行経路で結果を確認・記録したうえで旧ロックとして扱う（pipeline-watch-sweep は旧ロックの取り残し検知のみ継続）。
4. PR 本文・コメントの読み取りは最小回数にする。取得した原文は同じ処理の中で使い切る。台帳や PIPELINE に新しい記録があるものは読み直さない。
5. GitHub の読み取りは VM から直接行わない。まず台帳に同じ head の記録がないか確かめ、必要な確認だけを ci bridge／Host 側 gh 経由で行う。取得した原文は同じ処理の中で使い切る。
