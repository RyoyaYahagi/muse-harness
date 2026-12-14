#!/usr/bin/env python3
"""テスト規律の差分チェック。

unified diff を読み、テストスイートの後退を決定論で検出する:
- skip の追加（XCTSkip / .skip( / it.skip / xit( / pytest.mark.skip 等）
- テストケース総数の純減（削除されたテスト定義が追加分を上回る）
- テストファイルの丸ごと削除

使い方:
  test_diff_check.py --diff <file>
  git diff <range> | test_diff_check.py        （標準入力）
  --json で機械可読出力。

終了コード: 検出あり=1（最終確認で理由の確認が必要）／なし=0。
red-first（新規テストが旧実装で落ちること）を実施したかどうかは
差分からは判定できない。証跡の確認は最終確認の仕事として残る。

根拠ルール: AGENTS.md「開発パイプラインのテスト規律」（2000-01-01）。
"""
import argparse
import json
import re
import sys

TEST_PATH_PATTERNS = [
    re.compile(r"(^|/)(Tests?|UITests|__tests__|spec)(/|$)"),
    re.compile(r"(Tests|Test|UITests)\.swift$"),
    re.compile(r"\.(test|spec)\.(ts|tsx|js|jsx)$"),
    re.compile(r"(^|/)test_[^/]*\.py$"),
    re.compile(r"_test\.(py|go)$"),
    re.compile(r"_test\.go$"),
]

TEST_DEF_PATTERNS = [
    re.compile(r"\bfunc\s+test\w*\s*\("),          # Swift / XCTest
    re.compile(r"\bfunc\s+Test\w*\s*\("),          # Go
    re.compile(r"\bdef\s+test_\w+\s*\("),          # Python
    re.compile(r"\b(it|test)\s*\(\s*['\"]"),       # JS / TS
    re.compile(r"\bfunc\s+Test\w*\s*\([^)]*\)\s*\{"),  # Go (重複防止は数え方で吸収)
]

SKIP_PATTERNS = [
    (re.compile(r"XCTSkip"), "XCTSkip"),
    (re.compile(r"\.skip\s*\("), ".skip()"),
    (re.compile(r"\b(it|test|describe)\.skip\b"), "it/test.skip"),
    (re.compile(r"\b(xit|xdescribe|xtest)\s*\("), "xit/xdescribe"),
    (re.compile(r"@unittest\.skip"), "unittest.skip"),
    (re.compile(r"pytest\.mark\.skip"), "pytest.mark.skip"),
    (re.compile(r"pytest\.skip\s*\("), "pytest.skip()"),
    (re.compile(r"@Disabled\b"), "@Disabled"),
    (re.compile(r"@Ignore\b"), "@Ignore"),
    (re.compile(r"\bt\.Skip\s*\("), "t.Skip()"),
    (re.compile(r"@DisabledTest"), "@DisabledTest"),
]

ASSERT_PATTERNS = [
    re.compile(r"XCTAssert"),
    re.compile(r"\bexpect\s*\("),
    re.compile(r"\bassert\b"),
]


def is_test_path(path: str) -> bool:
    return any(p.search(path) for p in TEST_PATH_PATTERNS)


def count_defs(line: str) -> int:
    # Go の2パターンが同一行で二重に数えないよう、パターンごとに最大1回まで
    n = 0
    seen_go = False
    for pat in TEST_DEF_PATTERNS:
        if pat.search(line):
            if "Test" in pat.pattern and "\\(" in pat.pattern and "func" in pat.pattern:
                if seen_go:
                    continue
                seen_go = True
            n += 1
    return n


def check(diff_text: str):
    findings = []
    stats = {
        "test_files_touched": set(),
        "defs_added": 0,
        "defs_removed": 0,
        "asserts_added": 0,
        "asserts_removed": 0,
        "deleted_test_files": [],
        "skips_added": [],
    }
    current_path = None
    deleted_file = False
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            if deleted_file and current_path and is_test_path(current_path):
                stats["deleted_test_files"].append(current_path)
                findings.append({
                    "kind": "deleted_test_file",
                    "file": current_path,
                    "detail": "テストファイルが丸ごと削除されている",
                })
            current_path = None
            deleted_file = False
            m = re.search(r" b/(.+)$", raw)
            if m:
                current_path = m.group(1)
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target == "/dev/null":
                deleted_file = True
            elif target.startswith("b/"):
                current_path = target[2:]
            continue
        if raw.startswith("--- ") or raw.startswith("@@"):
            continue
        if current_path is None or not is_test_path(current_path):
            continue
        stats["test_files_touched"].add(current_path)
        if raw.startswith("+") and not raw.startswith("+++"):
            line = raw[1:]
            stats["defs_added"] += count_defs(line)
            stats["asserts_added"] += sum(1 for p in ASSERT_PATTERNS if p.search(line))
            for pat, label in SKIP_PATTERNS:
                if pat.search(line):
                    stats["skips_added"].append({"file": current_path, "pattern": label})
                    findings.append({
                        "kind": "skip_added",
                        "file": current_path,
                        "detail": f"skip の追加（{label}）: {line.strip()[:100]}",
                    })
        elif raw.startswith("-") and not raw.startswith("---"):
            line = raw[1:]
            stats["defs_removed"] += count_defs(line)
            stats["asserts_removed"] += sum(1 for p in ASSERT_PATTERNS if p.search(line))
    if deleted_file and current_path and is_test_path(current_path):
        stats["deleted_test_files"].append(current_path)
        findings.append({
            "kind": "deleted_test_file",
            "file": current_path,
            "detail": "テストファイルが丸ごと削除されている",
        })
    net = stats["defs_added"] - stats["defs_removed"]
    if net < 0:
        findings.append({
            "kind": "test_count_decreased",
            "file": None,
            "detail": f"テスト定義が純減（追加 {stats['defs_added']} / 削除 {stats['defs_removed']} / 差し引き {net}）",
        })
    stats["test_files_touched"] = sorted(stats["test_files_touched"])
    return findings, stats


def main():
    ap = argparse.ArgumentParser(description="テスト規律の差分チェック")
    ap.add_argument("--diff", help="unified diff のファイルパス（省略時は標準入力）")
    ap.add_argument("--json", action="store_true", help="機械可読出力")
    args = ap.parse_args()
    if args.diff:
        with open(args.diff, encoding="utf-8") as fh:
            diff_text = fh.read()
    else:
        diff_text = sys.stdin.read()
    findings, stats = check(diff_text)
    if args.json:
        print(json.dumps({"findings": findings, "stats": stats}, ensure_ascii=False, indent=2))
    else:
        print(f"テストファイル: {len(stats['test_files_touched'])} 件 / テスト定義: +{stats['defs_added']} -{stats['defs_removed']} / アサーション: +{stats['asserts_added']} -{stats['asserts_removed']}")
        if findings:
            print(f"検出 {len(findings)} 件（最終確認で理由の確認が必要）:")
            for f in findings:
                loc = f["file"] or "(全体)"
                print(f"  - [{f['kind']}] {loc}: {f['detail']}")
        else:
            print("検出なし")
    print("限界: red-first の実施有無とアサーション弱体化の意味判定は差分から判定できない（証跡と最終確認の仕事）。", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
