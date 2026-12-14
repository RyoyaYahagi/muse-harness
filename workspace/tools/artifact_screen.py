#!/usr/bin/env python3
"""artifact_screen.py — 個人公開のモデル／コードの安全性チェック（機械部分）。

使い方:
  python3 artifact_screen.py hf <namespace/model> [--out report.md]
  python3 artifact_screen.py github <owner/repo> [--out report.md]

重みはダウンロードしない。取得するのはファイル一覧と小さなテキスト
ファイル（config 類・テンプレート・README）だけ。
判定は「安全の保証」ではなく、人のレビューに渡す証跡の生成。
終了コード: 0=機械チェック完了（要否は本文の総合判定）, 2=取得失敗
"""
import json, re, sys, urllib.request, urllib.error

UA = {"User-Agent": "artifact-screen/1.0"}
SUSPICIOUS_PHRASES = [
    r"ignore (all )?(previous|prior) instructions",
    r"指示を無視", r"外部(に|へ)送信", r"send (it |the )?(to|data)",
    r"upload", r"exfiltrat", r"curl\s+https?://", r"wget\s+https?://",
    r"requests\.(post|put)\(", r"urllib.*urlopen",
]
WEIGHT_EXTS = (".safetensors", ".bin", ".pt", ".pth", ".ckpt", ".gguf", ".onnx")
PICKLE_EXTS = (".bin", ".pt", ".pth", ".ckpt", ".pkl", ".pickle")

def fetch(url, limit=2_000_000):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(limit + 1)
    return data[:limit]

def fetch_text(url, limit=500_000):
    return fetch(url, limit).decode("utf-8", errors="replace")

def scan_text(name, text, findings):
    for m in re.finditer(r"https?://[^\s\"'<>)\]]+", text):
        findings["urls"].add(m.group(0)[:200])
    for pat in SUSPICIOUS_PHRASES:
        if re.search(pat, text, re.IGNORECASE):
            findings["suspicious"].append(f"{name}: /{pat}/")
    for m in re.finditer(r"[A-Za-z0-9+/=]{200,}", text):
        findings["suspicious"].append(f"{name}: 長いBase64状ブロック ({len(m.group(0))}字)")

def screen_hf(repo):
    out = {"kind": "hf", "repo": repo, "checks": [], "files": [],
           "template": None}
    findings = {"urls": set(), "suspicious": []}
    info = json.loads(fetch_text(f"https://huggingface.co/api/models/{repo}?blobs=true"))
    siblings = info.get("siblings", [])
    for s in siblings:
        out["files"].append((s.get("rfilename", ""), s.get("size")))
    names = [n for n, _ in out["files"]]
    weights = [n for n in names if n.lower().endswith(WEIGHT_EXTS)]
    has_safetensors = any(n.lower().endswith(".safetensors") for n in weights)
    pickle_weights = [n for n in weights
                      if n.lower().endswith(PICKLE_EXTS)
                      and not n.lower().endswith(".gguf")]
    if has_safetensors and not pickle_weights:
        out["checks"].append(("重み形式", "PASS", "safetensors のみ（データのみ形式）"))
    elif has_safetensors and pickle_weights:
        out["checks"].append(("重み形式", "WARN",
            f"safetensors と pickle 系が混在: {pickle_weights}"))
    elif weights:
        out["checks"].append(("重み形式", "FAIL",
            f"pickle 系のみ: {weights}（読み込まないこと）"))
    else:
        out["checks"].append(("重み形式", "WARN", "重みファイルが一覧にない"))
    py_files = [n for n in names if n.endswith(".py")]
    if py_files:
        out["checks"].append(("カスタムコード", "WARN", f".py 同梱: {py_files}"))
    else:
        out["checks"].append(("カスタムコード", "PASS", ".py ファイルなし"))
    text_files = [n for n in names if n in (
        "config.json", "generation_config.json", "tokenizer_config.json",
        "chat_template.jinja", "README.md", "special_tokens_map.json",
        "processor_config.json", "preprocessor_config.json")]
    for n in text_files:
        try:
            text = fetch_text(f"https://huggingface.co/{repo}/resolve/main/{n}")
        except Exception as e:
            out["checks"].append((f"取得 {n}", "WARN", f"取得失敗: {e}"))
            continue
        scan_text(n, text, findings)
        if n == "config.json":
            try:
                cfg = json.loads(text)
                if "auto_map" in cfg:
                    out["checks"].append(("auto_map", "WARN",
                        f"config に auto_map（カスタムコード実行）: {cfg['auto_map']}"))
            except Exception:
                pass
        if n == "tokenizer_config.json":
            try:
                tc = json.loads(text)
                if tc.get("chat_template"):
                    out["template"] = tc["chat_template"]
            except Exception:
                pass
        if n == "chat_template.jinja":
            out["template"] = text
    if out["template"]:
        scan_text("chat_template", out["template"], findings)
        out["checks"].append(("チャットテンプレート", "INFO",
            f"{len(out['template'])}字。全文を付録に収録（人の目で確認）"))
    else:
        out["checks"].append(("チャットテンプレート", "INFO", "同梱なし（ベース側のものを使う想定）"))
    if findings["suspicious"]:
        out["checks"].append(("不審パターン", "WARN", "; ".join(sorted(set(findings["suspicious"]))[:10])))
    else:
        out["checks"].append(("不審パターン", "PASS", "テキストファイル内に検出なし"))
    hosts = sorted({re.sub(r"https?://([^/]+).*", r"\1", u) for u in findings["urls"]})
    out["checks"].append(("URLホスト", "INFO", ", ".join(hosts) if hosts else "なし"))
    out["card"] = {k: info.get(k) for k in ("author", "license", "pipeline_tag", "downloads", "lastModified")}
    if isinstance(info.get("cardData"), dict):
        out["card"]["license"] = info["cardData"].get("license", out["card"]["license"])
    return out

def screen_github(repo):
    out = {"kind": "github", "repo": repo, "checks": [], "files": [], "template": None}
    findings = {"urls": set(), "suspicious": []}
    meta = json.loads(fetch_text(f"https://api.github.com/repos/{repo}"))
    owner_type = meta.get("owner", {}).get("type")
    out["checks"].append(("所有者種別", "INFO", f"{meta.get('owner', {}).get('login')} / {owner_type}"))
    tree = json.loads(fetch_text(
        f"https://api.github.com/repos/{repo}/git/trees/{meta.get('default_branch', 'main')}?recursive=1"))
    items = tree.get("tree", [])
    for it in items:
        if it.get("type") == "blob":
            out["files"].append((it.get("path", ""), it.get("size")))
    names = [n for n, _ in out["files"]]
    risky = [n for n in names if n.lower().endswith(
        (".sh", ".bash", ".ps1", ".bat", ".exe", ".dll", ".so"))]
    code = [n for n in names if n.lower().endswith((".py", ".js", ".ts", ".rb"))]
    install = [n for n in names if n.split("/")[-1] in (
        "setup.py", "install.sh", "postinstall.js", "Makefile", "package.json")]
    out["checks"].append(("実行系ファイル", "WARN" if risky else "PASS",
        f"シェル/バイナリ: {risky[:10]}" if risky else "なし"))
    out["checks"].append(("コードファイル", "INFO", f"{len(code)}件（人のレビュー対象）"))
    out["checks"].append(("導入系ファイル", "WARN" if install else "INFO",
        f"{install}" if install else "なし"))
    out["card"] = {"stars": meta.get("stargazers_count"),
                   "pushed_at": meta.get("pushed_at"),
                   "license": (meta.get("license") or {}).get("spdx_id")}
    for n in names:
        if n.split("/")[-1].lower().startswith("readme"):
            try:
                scan_text(n, fetch_text(f"https://raw.githubusercontent.com/{repo}/{meta.get('default_branch', 'main')}/{n}"), findings)
            except Exception:
                pass
            break
    if findings["suspicious"]:
        out["checks"].append(("不審パターン", "WARN", "; ".join(sorted(set(findings["suspicious"]))[:10])))
    else:
        out["checks"].append(("不審パターン", "PASS", "README 内に検出なし"))
    return out

def verdict(checks):
    levels = [c[1] for c in checks]
    if "FAIL" in levels:
        return "BLOCK（このまま実行しない）"
    if "WARN" in levels:
        return "REVIEW（人のレビューで WARN を潰してから実行）"
    return "機械チェック通過（人のレビューは別途必須）"

def render(o):
    lines = [f"# 安全性スクリーニング（機械）: {o['repo']}", "",
             f"- 種別： {o['kind']}／総合： **{verdict(o['checks'])}**",
             f"- メタ： {json.dumps(o.get('card', {}), ensure_ascii=False)}", "",
             "## チェック結果", "",
             "| 項目 | 判定 | 内容 |", "|---|---|---|"]
    for name, level, detail in o["checks"]:
        lines.append(f"| {name} | {level} | {detail} |")
    lines += ["", f"## ファイル一覧（{len(o['files'])}件）", ""]
    for n, s in o["files"]:
        lines.append(f"- {n} ({s if s is not None else '?'} bytes)")
    if o.get("template"):
        lines += ["", "## チャットテンプレート全文（人の目で確認）", "",
                  "```", o["template"][:8000], "```"]
    return "\n".join(lines) + "\n"

def main():
    args = sys.argv[1:]
    out_path = None
    if "--out" in args:
        i = args.index("--out")
        out_path = args[i + 1]
        args = args[:i] + args[i + 2:]
    kind, repo = args[0], args[1]
    try:
        result = screen_hf(repo) if kind == "hf" else screen_github(repo)
    except (urllib.error.URLError, Exception) as e:
        print(f"取得失敗: {e}", file=sys.stderr)
        return 2
    text = render(result)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {out_path}")
    print(text)
    return 0

if __name__ == "__main__":
    sys.exit(main())
