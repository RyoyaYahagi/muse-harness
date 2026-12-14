#!/usr/bin/env python3
"""env_vault_localize.py — 公開収録コピーへローカルの実値を埋め込む。

公開 repo の収集コピーは実識別子・実ポート・モデル名等を
プレースホルダ／ダミー値／環境変数に伏せてある。本番へ配備する
ときは、この道具で repo 外のローカル設定ファイル
（既定: ~/workspace/tools/env-vault-private/local-values.json）から
実値を埋め込んだ配備用ツリーを別ディレクトリに作る。repo 自体は
書き換えず、実値ファイルも repo の中には置かない（どちらも
実行時に拒否する）。

設定ファイルの形（見本は local-values.example.json）:
  {
    "env": {"BRIDGES_HOST": "<実ホスト>", ...},
    "replacements": {"<tailnet-host>": "<実ホスト>", "10010": "10010"},
    "files": {"workspace/tools/bridges/bridges.py":
              {"replacements": {"<strong-model>": "<実モデル名>"}}},
    "required": ["<tailnet-host>", "<container>"]
  }
- replacements は全ファイル共通、files.<相対パス>.replacements は
  そのファイルだけに効く（同名プレースホルダが文脈で別の実値を
  指す場合の上書き）。数字だけのキーは単語境界で置換する
  （ダミーポートの埋め込み用。部分文字列の誤置換を避ける）。
- env は配備用ツリー直下の .env.local（0600）に書き出す。
  環境変数化された定数はそちらで埋める。env の値にも replacements
  （全ファイル共通分）を適用するので、env 値にプレースホルダを
  残したまま書いても実値へ置換される。required の残存検査も
  .env.local に対して行う。
- 第三者ディレクトリ（THIRD_PARTY_PREFIXES）は置換・残存検査の
  対象から除外し、そのまま複製する。第三者著作物（改変禁止
  ライセンスの同梱文書を含む）を自動置換で書き換えないため。
- required に挙げたプレースホルダが配備用ツリーに残っていたら
  失敗として止める（fail-closed）。--allow-unresolved で
  警告に落とせるが、配備前の確認用に限る。

使い方:
  env_vault_localize.py --repo ~/workspace/env-vault \
      --out /tmp/deploy-tree [--config <path>] [--allow-unresolved]
最後の1行に JSON サマリを出す。終了コード: 0=ok, 2=未解決残存,
1=その他の失敗。
"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

HOME = Path.home()
DEFAULT_CONFIG = (HOME / "workspace" / "tools" / "env-vault-private"
                  / "local-values.json")
SKIP_DIRS = {".git", "__pycache__"}
# 第三者著作物の同梱ディレクトリ（repo ルート LICENSE の除外一覧と
# 対応）。ここは置換せずそのまま複製する。パスは repo 相対の
# 前方一致で判定し、収録レイアウトが workspace/ 配下でも直下でも
# 当たるよう両形を置く。
THIRD_PARTY_PREFIXES = (
    "workspace/tools/dataflow-kit/",
    "workspace/tools/mathjax/",
    "tools/dataflow-kit/",
    "tools/mathjax/",
)


def _is_third_party(rel: str) -> bool:
    return rel.startswith(THIRD_PARTY_PREFIXES)


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _git_root(path: Path) -> Path | None:
    """path 自身または祖先にある git 作業ツリーのルートを返す。"""
    p = path.resolve()
    for cand in [p, *p.parents]:
        if (cand / ".git").exists():
            return cand
    return None


def _reject_writeback(repo: Path, out: Path,
                      config: Path | None = None) -> None:
    """実値入りツリー／実値設定を git 作業ツリー内へ置かせない。

    --repo が git ルートの配下（例: <git-root>/workspace）でも、
    出力先がその git ルート内なら書き戻しとして拒否する。任意の
    git 作業ツリー内への出力・設定配置も同じく拒否する。
    """
    repo_root = _git_root(repo) or repo.resolve()
    if _is_within(out, repo) or _is_within(out, repo_root):
        raise SystemExit("配備用ツリーは repo（git ルート含む）の外に置くこと")
    if _git_root(out) is not None:
        raise SystemExit("配備用ツリーは git 作業ツリーの外に置くこと")
    if config is not None:
        if _is_within(config, repo) or _is_within(config, repo_root):
            raise SystemExit("実値の設定ファイルは repo の外に置くこと")
        if _git_root(config) is not None:
            raise SystemExit(
                "実値の設定ファイルは git 作業ツリーの外に置くこと")


def load_config(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"ローカル設定ファイルが無い: {path}")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise SystemExit("ローカル設定ファイルは JSON オブジェクトであること")
    return cfg


def apply_replacements(text: str, replacements: dict) -> tuple[str, int]:
    """置換表を適用する。長いキーから先に当て、部分重なりを避ける。"""
    n = 0
    for key in sorted(replacements, key=len, reverse=True):
        val = str(replacements[key])
        if key.isdigit():
            text, k = re.subn(rf"(?<!\d){re.escape(key)}(?!\d)", val, text)
        else:
            k = text.count(key)
            if k:
                text = text.replace(key, val)
        n += k
    return text, n


def localize(repo: Path, out: Path, cfg: dict,
             config: Path | None = None,
             only: list[str] | None = None) -> dict:
    # only: repo 相対パスの前方一致リスト。指定時はその配下だけを
    # 複製・置換する部分導入モード（部品単位の取り入れ用）。
    _reject_writeback(repo, out, config)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"出力先が空でないため止める: {out}")
    out.mkdir(parents=True, exist_ok=True)
    global_repl = cfg.get("replacements") or {}
    per_file = cfg.get("files") or {}
    required = list(cfg.get("required") or [])
    stats = {"files": 0, "replaced": 0, "unresolved": {}}
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            src = Path(dirpath) / fn
            rel = src.relative_to(repo).as_posix()
            if only and not any(rel == o or rel.startswith(o.rstrip("/") + "/")
                                 for o in only):
                continue
            dest = out / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            raw = src.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                dest.write_bytes(raw)
                stats["files"] += 1
                continue
            if _is_third_party(rel):
                # 第三者著作物は書き換えない（複製のみ、残存検査もしない）
                dest.write_text(text, encoding="utf-8")
                shutil.copymode(src, dest)
                stats["files"] += 1
                continue
            repl = dict(global_repl)
            repl.update((per_file.get(rel) or {}).get("replacements") or {})
            text, k = apply_replacements(text, repl)
            stats["replaced"] += k
            for token in required:
                if token in text:
                    stats["unresolved"].setdefault(token, []).append(rel)
            dest.write_text(text, encoding="utf-8")
            shutil.copymode(src, dest)
            stats["files"] += 1
    env = cfg.get("env") or {}
    if env:
        # env 値にも全ファイル共通の replacements を適用する
        # （例: "/home/<container-user>/..." のまま書かれた値）。
        # 置換後も required が残れば未解決として止める。
        resolved_env = {}
        for k, v in env.items():
            value, n = apply_replacements(str(v), global_repl)
            stats["replaced"] += n
            resolved_env[k] = value
            for token in required:
                if token in value:
                    stats["unresolved"].setdefault(token, []).append(
                        ".env.local")
        lines = [f"{k}={v}" for k, v in sorted(resolved_env.items())]
        env_path = out / ".env.local"
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        env_path.chmod(0o600)
        stats["env_keys"] = sorted(env)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--allow-unresolved", action="store_true")
    ap.add_argument("--only", action="append", default=None,
                    metavar="REL_PREFIX",
                    help="部分導入: repo 相対パスの前方一致（複数可）。"
                         "指定した配下だけを複製・置換する")
    args = ap.parse_args()
    repo = Path(args.repo).expanduser()
    config = Path(args.config).expanduser()
    cfg = load_config(config)
    stats = localize(repo, Path(args.out).expanduser(), cfg,
                     config=config, only=args.only)
    print(json.dumps(stats, ensure_ascii=False))
    if stats["unresolved"] and not args.allow_unresolved:
        print("未解決のプレースホルダが残っているため配備不可: "
              + ", ".join(sorted(stats["unresolved"])), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
