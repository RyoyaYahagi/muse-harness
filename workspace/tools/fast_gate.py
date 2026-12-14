#!/usr/bin/env python3
"""Fast Gate / Full Gate for the Python tools tree (stdlib only, offline).

  fast_gate.py [FILE ...]        Fast Gate. FILE を渡すと変更範囲だけを見る。
                                 FILE なしはツリー全体を fast 層で見る。
  fast_gate.py --full            Full Gate（全テスト＋重い確認）。

段（前の段が落ちたら後の段は走らせない）:
  1 compile  全 .py の構文・コンパイル（SyntaxWarning も失敗扱い）
  2 names    対象モジュールの未定義グローバル名（型検査の代替の最小限）
  3 import   対象モジュールと、それを import するモジュールの import スモーク
  4 tests    対象に依存する fast テスト（--full では全テスト）

終了コード: 0=PASS 1=FAIL 2=設定・引数の誤り 3=TIMEOUT（時間上限で打ち切り）
"""
import argparse
import ast
import builtins
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import symtable
import tempfile
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

EXIT_PASS, EXIT_FAIL, EXIT_CONFIG, EXIT_TIMEOUT = 0, 1, 2, 3
FAST_BUDGET = 60.0
FULL_BUDGET = 900.0
# 1本のハングで全体の上限まで待たされると、どこが悪いかの報告が遅れる。
IMPORT_ITEM_CAP = 15.0
MAX_REASON_LINES = 12
SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "node_modules"}
# venv が作る子だけを落とす。venv の置き場所そのものには、その venv で動かす
# 自前のスクリプトが置かれることがあるため残す。
VENV_CHILDREN = {"bin", "lib", "lib64", "include", "share", "Scripts", "Lib", "Include"}
# pyvenv.cfg の無い実行環境（conda、同梱ランタイム、pip --target）でも名前で分かる部分。
RUNTIME_DIRS = {"site-packages", "dist-packages"}
_LIB_DIR = re.compile(r"lib(64)?")
_STDLIB_DIR = re.compile(r"python\d+\.\d+t?")
MODULE_DUNDERS = {"__file__", "__name__", "__doc__", "__builtins__", "__spec__",
                  "__loader__", "__package__", "__path__", "__cached__",
                  "__annotations__", "__dict__", "__class__",
                  # 他 OS でだけ在る組み込み。except 節で参照しても Linux では評価されない。
                  "WindowsError"}

# 子プロセス側の起動コード。ネットワークを塞ぐのは、オフラインで決定的に
# 動くことをゲートが保証するため（外部依存のあるテストは fast に置けない）。
CHILD_BOOT = r'''
import json, os, socket, sys, threading
# ゲート本体が SIGKILL されると片付けが走らないため、子が親の死を見て自分の
# グループごと消える。テストが time.sleep や os を差し替えても効くよう先に握る。
_ppid, _getppid, _killpg, _exit = os.getppid(), os.getppid, os.killpg, os._exit
def _orphan_watch():
    ev = threading.Event()
    while not ev.wait(0.2):
        if _getppid() != _ppid:
            try:
                _killpg(0, 9)
            finally:
                _exit(70)
threading.Thread(target=_orphan_watch, daemon=True).start()
def _deny(*a, **k):
    raise OSError("fast_gate: network is disabled inside the gate")
for _n in ("connect", "connect_ex", "sendto", "sendmsg"):
    setattr(socket.socket, _n, _deny)
socket.create_connection = _deny
socket.getaddrinfo = _deny
mode, target, result_path = sys.argv[1:4]
tdir = os.path.dirname(target)
sys.path.insert(0, tdir)
stem = os.path.splitext(os.path.basename(target))[0]
out = {"ok": False}
try:
    if mode == "import":
        import subprocess, importlib.util, re
        def _nospawn(*a, **k):
            raise OSError("fast_gate: subprocess spawn at import time")
        subprocess.Popen = _nospawn
        os.system = _nospawn
        sys.argv = [target]
        name = "_fastgate_" + re.sub(r"\W", "_", stem)
        spec = importlib.util.spec_from_file_location(name, target)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        out = {"ok": True}
    else:
        import unittest
        sys.argv = [target]
        suite = unittest.TestLoader().loadTestsFromName(stem)
        r = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
        out = {"ok": r.wasSuccessful() and r.testsRun > 0, "run": r.testsRun,
               "skipped": len(r.skipped), "failures": len(r.failures),
               "errors": len(r.errors)}
finally:
    with open(result_path, "w") as f:
        json.dump(out, f)
'''


class ConfigError(Exception):
    pass


# 外から止められたとき（停止弁の打ち切りなど）に子が孤児として残らないよう、
# 動いている子のプロセスグループを覚えておく。
_LIVE = set()
_LIVE_LOCK = threading.Lock()
_TMP_BASES = []
_LABEL = ["FAST_GATE"]


def _kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _on_signal(signum, _frame):
    with _LIVE_LOCK:
        pids = list(_LIVE)
    for pid in pids:
        _kill_group(pid)
    for d in _TMP_BASES:
        shutil.rmtree(d, ignore_errors=True)
    print(f"{_LABEL[0]} TIMEOUT stage=aborted signal={signal.Signals(signum).name}",
          flush=True)
    os._exit(EXIT_TIMEOUT)


def rel(root, p):
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return str(p)


def sweep_stale_tmp(base):
    """SIGKILL されたゲートの作業ディレクトリは本人が消せないので、次の起動で消す。"""
    for d in Path(base).glob("fast_gate-*-*"):
        try:
            pid = int(d.name.split("-")[1])
        except (IndexError, ValueError):
            continue
        try:
            os.kill(pid, 0)
            continue
        except ProcessLookupError:
            shutil.rmtree(d, ignore_errors=True)
        except PermissionError:
            continue


def _pruned(here, d, in_venv):
    if d in SKIP_DIRS or d.startswith(".") or d in RUNTIME_DIRS:
        return True
    if in_venv and d in VENV_CHILDREN:
        return True
    return bool(_LIB_DIR.fullmatch(here.name) and _STDLIB_DIR.fullmatch(d))


def list_py(root, exclude=()):
    """対象の .py と、どこにも当たらなかった exclude の一覧を返す。"""
    out, hit = [], set()
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        in_venv = "pyvenv.cfg" in filenames
        keep = []
        for d in sorted(dirnames):
            if _pruned(here, d, in_venv):
                continue
            r = rel(root, here / d)
            if r in exclude:
                hit.add(r)
                continue
            keep.append(d)
        dirnames[:] = keep
        for fn in sorted(filenames):
            if fn.endswith(".py"):
                r = rel(root, here / fn)
                if r in exclude:
                    hit.add(r)
                    continue
                out.append(here / fn)
    return out, sorted(set(exclude) - hit)


def load_manifest(path, root):
    if not path.is_file():
        raise ConfigError(f"manifest not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ConfigError(f"manifest unreadable: {path}: {e}")
    tests = data.get("tests", {})
    for name, spec in tests.items():
        if spec.get("tier") not in ("fast", "full"):
            raise ConfigError(f"manifest: {name}: tier must be fast|full")
    exclude = data.get("exclude", {})
    if not isinstance(exclude, dict):
        raise ConfigError("manifest: exclude must map path -> reason")
    norm = {}
    for k, why in exclude.items():
        pk = PurePosixPath(k) if isinstance(k, str) and k else None
        # 理由の無い除外は、後から外してよいかを誰も判断できなくなる。
        if pk is None or pk.is_absolute() or not pk.parts or ".." in pk.parts \
                or not isinstance(why, str) or not why.strip():
            raise ConfigError(f"manifest: exclude: {k!r}: needs a relative path "
                              f"inside the root and a reason")
        norm[pk.as_posix()] = why
    data["exclude"] = norm
    return data


# ---- 段1: compile -------------------------------------------------------

def stage_compile(files, root, deadline):
    errors, parsed = [], {}
    for p in files:
        if time.monotonic() > deadline:
            return errors, parsed, True
        try:
            src = p.read_bytes()
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                compile(src, str(p), "exec", dont_inherit=True)
                parsed[p] = (src, ast.parse(src, str(p)))
        except (SyntaxError, SyntaxWarning, ValueError) as e:
            line = getattr(e, "lineno", None)
            msg = getattr(e, "msg", None) or str(e)
            errors.append(f"SYNTAX {rel(root, p)}:{line or '?'}: {msg}")
        except OSError as e:
            errors.append(f"READ {rel(root, p)}: {e}")
    return errors, parsed, False


# ---- 段2: names ---------------------------------------------------------

def _walk_tables(t):
    yield t
    for c in t.get_children():
        yield from _walk_tables(c)


def _top_table(src, filename):
    text = src.decode("utf-8", "replace") if isinstance(src, bytes) else src
    return symtable.symtable(text, filename, "exec")


def module_names(top):
    names = set()
    for s in top.get_symbols():
        if s.is_assigned() or s.is_imported() or s.is_namespace():
            names.add(s.get_name())
    for t in _walk_tables(top):
        for s in t.get_symbols():
            if s.is_declared_global() and (s.is_assigned() or s.is_imported()):
                names.add(s.get_name())
    return names


def _dynamic_namespace(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names):
            return True
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id in ("globals", "exec", "eval")):
            return True
        if isinstance(n, ast.FunctionDef) and n.name == "__getattr__" \
                and n.col_offset == 0:
            return True
    return False


def undefined_globals(src, tree, filename):
    """実行前に NameError になる綴り間違いを拾う。型検査の道具が無い環境での
    代替なので、誤検知を避けるため star import や globals() 操作のある
    モジュールは見ない（取りこぼしは Full Gate の全テストで補う）。"""
    if _dynamic_namespace(tree):
        return []
    top = _top_table(src, filename)
    defined = set(MODULE_DUNDERS) | set(dir(builtins)) | module_names(top)
    missing = set()
    for t in _walk_tables(top):
        for s in t.get_symbols():
            if not s.is_referenced() or s.get_name() in defined:
                continue
            if t is top:
                unresolved = not (s.is_assigned() or s.is_imported())
            else:
                # 3.12 の symtable は「top」という名前の関数を module 扱いし、引数や
                # 局所変数まで global と答えるため、束縛のある名前は除く。
                unresolved = s.is_global() and not (
                    s.is_assigned() or s.is_parameter() or s.is_imported())
            if unresolved:
                missing.add(s.get_name())
    if not missing:
        return []
    first = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id in missing and isinstance(n.ctx, ast.Load):
            first[n.id] = min(first.get(n.id, n.lineno), n.lineno)
    return sorted((first.get(m, 0), m) for m in missing)


def missing_from_imports(p, tree, resolve, parsed, cache):
    """関数内の遅延 import は import スモークでは実行されないため、
    `from <ツリー内モジュール> import 名前` の名前が相手に在るかを静的に照合する。"""
    out = []
    for n in ast.walk(tree):
        if not (isinstance(n, ast.ImportFrom) and n.module and n.level == 0
                and "." not in n.module):
            continue
        target = resolve.get(p, {}).get(n.module)
        if target is None or target not in parsed:
            continue
        if target not in cache:
            tsrc, ttree = parsed[target]
            cache[target] = (None if _dynamic_namespace(ttree)
                             else module_names(_top_table(tsrc, str(target))))
        names = cache[target]
        if names is None:
            continue
        for a in n.names:
            if a.name != "*" and a.name not in names:
                out.append((n.lineno, a.name, target))
    return out


def stage_names(targets, import_check, parsed, resolve, root, deadline):
    errors, cache = [], {}
    for p in targets:
        if time.monotonic() > deadline:
            return errors, True
        if p not in parsed:
            continue
        src, tree = parsed[p]
        for line, name in undefined_globals(src, tree, str(p)):
            errors.append(f"NAME {rel(root, p)}:{line}: undefined name '{name}'")
    for p in import_check:
        if time.monotonic() > deadline:
            return errors, True
        for line, name, target in missing_from_imports(p, parsed[p][1], resolve,
                                                       parsed, cache):
            errors.append(f"NAME {rel(root, p)}:{line}: '{name}' is not defined in "
                          f"{rel(root, target)}")
    return errors, False


# ---- import グラフ --------------------------------------------------------

def local_imports(tree):
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            names.add(n.module.split(".")[0])
    return names


def build_graph(parsed):
    by_stem = {}
    for p in parsed:
        by_stem.setdefault(p.stem, []).append(p)
    graph, resolve = {}, {}
    for p, (_, tree) in parsed.items():
        deps, res = set(), {}
        for name in local_imports(tree):
            cands = by_stem.get(name, [])
            same_dir = [c for c in cands if c.parent == p.parent]
            # 同名が複数あるときは隣のファイルを優先（スクリプト実行時の sys.path[0] と同じ）。
            if same_dir:
                res[name] = same_dir[0]
            elif len(cands) == 1:
                res[name] = cands[0]
        deps = set(res.values())
        deps.discard(p)
        graph[p], resolve[p] = deps, res
    return graph, resolve


def closure(starts, graph):
    seen, stack = set(), list(starts)
    while stack:
        p = stack.pop()
        if p in seen:
            continue
        seen.add(p)
        stack.extend(graph.get(p, ()))
    return seen


def reverse_closure(changed, graph):
    rev = {}
    for p, deps in graph.items():
        for d in deps:
            rev.setdefault(d, set()).add(p)
    return closure(changed, rev)


def is_unittest_module(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef):
            for b in n.bases:
                if ast.unparse(b).endswith("TestCase"):
                    return True
    return False


# ---- 子プロセス -----------------------------------------------------------

def run_child(mode, target, root, env_extra, deadline, cap, tmp_base):
    """戻り値: (status, detail, info)。status は pass|fail|timeout。"""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return "timeout", "not started (budget exhausted)", {}
    timeout = min(remaining, cap) if cap else remaining
    work = Path(tempfile.mkdtemp(prefix="fg-", dir=tmp_base))
    home = work / "home"
    home.mkdir()
    result_path = work / "result.json"
    # 呼び出し元の環境を引き継がないのは、実行者ごとに結果が変わらないようにするため。
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home),
           "TMPDIR": str(work), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
           "TZ": env_extra.pop("TZ", "UTC") if env_extra else "UTC",
           "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONIOENCODING": "utf-8"}
    for k, v in (env_extra or {}).items():
        env[k] = v.replace("{root}", str(root))
    cmd = [sys.executable, "-s", "-P", "-c", CHILD_BOOT, mode, str(target),
           str(result_path)]
    try:
        with _LIVE_LOCK:
            proc = subprocess.Popen(cmd, cwd=str(target.parent), env=env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, start_new_session=True)
            _LIVE.add(proc.pid)
        try:
            _, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # テストが孫プロセスを起こしていても残さないよう、グループごと止める。
            _kill_group(proc.pid)
            proc.communicate()
            return "timeout", f"killed after {timeout:.1f}s", {}
        finally:
            # 正常終了でも、テストが置き去りにした孫プロセスは次の実行を汚すので止める。
            _kill_group(proc.pid)
            with _LIVE_LOCK:
                _LIVE.discard(proc.pid)
        try:
            info = json.loads(result_path.read_text())
        except (OSError, ValueError):
            info = {"ok": False}
        if proc.returncode == 0 and info.get("ok"):
            return "pass", "", info
        return "fail", summarize_failure(err.decode("utf-8", "replace"), mode, info), info
    finally:
        shutil.rmtree(work, ignore_errors=True)


def summarize_failure(err, mode, info):
    lines = [ln for ln in err.splitlines() if ln.strip()]
    if mode == "test":
        if info.get("run") == 0 and not info.get("errors"):
            return "no tests ran"
        picked, blocks, cur = [], [], []
        for ln in lines:
            if ln.startswith("=" * 20):
                if cur:
                    blocks.append(cur)
                cur = []
            elif ln.startswith("-" * 20) or ln.startswith("Ran ") or ln.startswith("FAILED"):
                continue
            else:
                cur.append(ln)
        if cur:
            blocks.append(cur)
        for b in blocks:
            if b and (b[0].startswith("FAIL:") or b[0].startswith("ERROR:")):
                picked.append(b[0] + " -> " + b[-1].strip())
        if picked:
            return "\n".join(picked)
    tail = [ln for ln in lines if not ln.startswith("  ")]
    return tail[-1] if tail else (lines[-1] if lines else "exit non-zero, no output")


# ---- 本体 ---------------------------------------------------------------

def resolve_changed(args_files, root):
    changed, outside = [], []
    for f in args_files:
        p = Path(f)
        if not p.is_absolute():
            cwd_p = (Path.cwd() / p)
            p = cwd_p if cwd_p.exists() else (root / p)
        p = Path(os.path.normpath(p))
        try:
            p.relative_to(root)
        except ValueError:
            outside.append(f)
            continue
        if p.is_dir():
            # ディレクトリ指定で対象が空になると、何も見ずに PASS してしまう。
            changed.extend(q for q in sorted(p.rglob("*"))
                           if q.is_file() and "__pycache__" not in q.parts)
            continue
        changed.append(p)
    return changed, outside


def main(argv=None):
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="変更したファイル（省略時はツリー全体）")
    ap.add_argument("--full", action="store_true", help="Full Gate として走らせる")
    ap.add_argument("--root", help="ツリーのルート（既定: このスクリプトの置き場所）")
    ap.add_argument("--manifest", help="テスト分類（既定: <root>/fast_gate.json）")
    ap.add_argument("--budget", type=float, help="時間上限の秒数（fast 既定 60、full 既定 900）")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 2))
    ap.add_argument("-v", "--verbose", action="store_true", help="対象の一覧も出す")
    a = ap.parse_args(argv)

    t0 = time.monotonic()
    budget = a.budget if a.budget is not None else (FULL_BUDGET if a.full else FAST_BUDGET)
    deadline = t0 + budget
    root = Path(a.root).resolve() if a.root else here
    label = "FULL_GATE" if a.full else "FAST_GATE"
    _LABEL[0] = label

    def elapsed():
        return f"{time.monotonic() - t0:.2f}s"

    def finish(code, stage, reasons, extra=""):
        word = {EXIT_PASS: "PASS", EXIT_FAIL: "FAIL", EXIT_TIMEOUT: "TIMEOUT",
                EXIT_CONFIG: "ERROR"}[code]
        head = f"{label} {word}"
        if stage:
            head += f" stage={stage}"
        print(f"{head} {extra} time={elapsed()}".replace("  ", " "))
        for r in reasons[:MAX_REASON_LINES]:
            print("  " + r.replace("\n", "\n  "))
        if len(reasons) > MAX_REASON_LINES:
            print(f"  ... {len(reasons) - MAX_REASON_LINES} more")
        return code

    try:
        if not root.is_dir():
            raise ConfigError(f"root is not a directory: {root}")
        manifest = load_manifest(Path(a.manifest).resolve() if a.manifest
                                 else root / "fast_gate.json", root)
    except ConfigError as e:
        return finish(EXIT_CONFIG, "config", [str(e)])

    all_py, stale_exclude = list_py(root, manifest["exclude"])
    changed_mode = bool(a.files) and not a.full
    changed, outside = resolve_changed(a.files, root) if changed_mode else ([], [])

    errors, parsed, to = stage_compile(all_py, root, deadline)
    if to:
        return finish(EXIT_TIMEOUT, "compile", [f"budget {budget:.0f}s exceeded"])
    if errors:
        return finish(EXIT_FAIL, "compile", errors)

    graph, resolve = build_graph(parsed)
    if changed_mode:
        changed_py = [p for p in changed if p.suffix == ".py"]
        name_targets = [p for p in changed_py if p in parsed]
        import_targets = sorted(p for p in reverse_closure(changed_py, graph) if p in parsed)
    else:
        name_targets = list(parsed)
        import_targets = list(parsed)

    # enum の global_enum など、名前を動的に注入するモジュールは静的に判定できない。
    names_skip = set(manifest.get("names_skip", {}))
    name_targets = [p for p in name_targets if rel(root, p) not in names_skip]
    errors, to = stage_names(name_targets, import_targets, parsed, resolve, root, deadline)
    if to:
        return finish(EXIT_TIMEOUT, "names", [f"budget {budget:.0f}s exceeded"])
    if errors:
        return finish(EXIT_FAIL, "names", errors)

    # テストの選定
    mtests = manifest.get("tests", {})
    not_tests = set(manifest.get("not_tests", {}))
    skip_import = set(manifest.get("import_smoke_skip", {}))
    warns = [f"WARN exclude matches nothing: {r}" for r in stale_exclude]
    test_jobs = []
    known = {}
    for name, spec in mtests.items():
        p = root / name
        if not p.is_file():
            warns.append(f"WARN manifest test missing: {name}")
            continue
        known[p] = spec
    for p, (_, tree) in parsed.items():
        if p.name.startswith("test_") and p not in known and rel(root, p) not in not_tests \
                and is_unittest_module(tree):
            # 未分類のテストは落とすより走らせる方が安全（新しいテストの書き忘れ検知）。
            warns.append(f"WARN unclassified test treated as fast: {rel(root, p)}")
            known[p] = {"tier": "fast", "deps": []}
    changed_set = set(changed)
    for p, spec in sorted(known.items()):
        if spec["tier"] == "full" and not a.full:
            continue
        if changed_mode:
            starts = {p} | {root / d for d in spec.get("deps", [])}
            deps = closure(starts, graph) | starts
            if not (deps & changed_set):
                continue
        tz_list = spec.get("full_tz", []) if a.full else []
        for tz in [None] + tz_list:
            env = dict(spec.get("env", {}))
            if tz:
                env["TZ"] = tz
            test_jobs.append((p, env, tz))

    requires = manifest.get("import_smoke_requires", {})
    imp_jobs, imp_skipped = [], []
    for p in import_targets:
        r = rel(root, p)
        if r in skip_import or p in known:
            imp_skipped.append(r)
        elif any(not (p.parent / f).exists() for f in requires.get(r, [])):
            # 同梱データが無いツリー（写し）では import 自体が成り立たない。
            imp_skipped.append(r)
        else:
            imp_jobs.append(p)
    if a.verbose:
        print(f"targets: changed={[rel(root, p) for p in changed]} outside={outside}")
        print(f"import: {[rel(root, p) for p in imp_jobs]}")
        print(f"import skipped: {imp_skipped}")
        print(f"tests: {[rel(root, p) + (f'@{tz}' if tz else '') for p, _, tz in test_jobs]}")

    sweep_stale_tmp(tempfile.gettempdir())
    tmp_base = tempfile.mkdtemp(prefix=f"fast_gate-{os.getpid()}-")
    _TMP_BASES.append(tmp_base)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    results = []
    lock = threading.Lock()

    def do(kind, p, env, tz):
        cap = IMPORT_ITEM_CAP if kind == "import" else None
        r = run_child(kind, p, root, env, deadline, cap, tmp_base)
        with lock:
            results.append((kind, p, tz, r))

    try:
        with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
            futs = [ex.submit(do, "import", p, {}, None) for p in imp_jobs]
            futs += [ex.submit(do, "test", p, env, tz) for p, env, tz in test_jobs]
            for f in futs:
                f.result()
    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)

    fails, touts, not_started, nrun, nskip = [], [], 0, 0, 0
    order = {"import": 0, "test": 1}
    for kind, p, tz, (status, detail, info) in sorted(
            results, key=lambda r: (order[r[0]], rel(root, r[1]), r[2] or "")):
        tag = f"{kind.upper()} {rel(root, p)}" + (f" TZ={tz}" if tz else "")
        if kind == "test":
            nrun += info.get("run", 0)
            nskip += info.get("skipped", 0)
        if status == "timeout" and detail.startswith("not started"):
            not_started += 1
        elif status == "timeout":
            touts.append(f"{tag}: {detail}")
        elif status == "fail":
            fails.append(f"{tag}: {detail}")
    n_tests = len(test_jobs)
    extra = (f"mode={'full' if a.full else ('changed' if changed_mode else 'tree')}"
             f" compile={len(parsed)} names={len(name_targets)}"
             f" import={len(imp_jobs)}"
             + (f" import_skip={len(imp_skipped)}" if imp_skipped else "")
             + f" tests={n_tests}({nrun})"
             + (f" skipped={nskip}" if nskip else ""))
    if changed_mode:
        extra = f"changed={len(changed)}" + (f" outside={len(outside)}" if outside else "") \
            + " " + extra
    if touts or not_started:
        head = [f"budget {budget:g}s exceeded (import item cap {IMPORT_ITEM_CAP:g}s)"]
        if not_started:
            head.append(f"{not_started} item(s) not started")
        return finish(EXIT_TIMEOUT, "import/tests", head + touts + fails, extra)
    if fails:
        return finish(EXIT_FAIL, "import/tests", fails + warns, extra)
    return finish(EXIT_PASS, "", warns, extra)


if __name__ == "__main__":
    sys.exit(main())
