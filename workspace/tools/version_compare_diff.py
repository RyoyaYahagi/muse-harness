#!/usr/bin/env python3
"""版比較の集合差分（汎用・プロファイル方式）。

2つの測定出力（旧版・新版）を読み、スコープごとに
- 選択集合（自動確定など）の追加・削除
- rank1 集合の追加・削除
- スコアが変わった項目と前後の値
- 件数の対照
を決定論的に出力する。件数一致ではなく集合一致で比較するための道具で、
レビューブリーフに証跡としてそのまま貼る用途を想定する。

入力形式はプロファイル（JSON）で宣言する。プロファイルなしの既定値は、
2つの記録を突き合わせて一致を測る測定の形式の例である。別の測定対象は
自形式に合わせたプロファイルを書けば同じ比較ができる。

使い方:
  version_compare_diff.py <old.json> <new.json> [--profile P.json] [--anon] [--json]

プロファイルの項目（全て省略可、既定は上記の測定形式）:
  version_field  版名が入る最上位フィールド（見出し用）
  scopes         スコープ名の配列。null なら全体を単一スコープとして扱う
  items_key      スコープ内の項目リストのキー。null ならスコープ自体がリスト
  key            項目の同一性をなす dotted path の配列
  selected       「選択された」を表す真偽値フィールドの dotted path
  rank           順位フィールドの dotted path（1 が rank1）
  score          数値スコアの dotted path
  counts         件数対照に出す [ラベル, dotted path] の配列
  labels         {selected, rank1, score, items} の表示名
  anon_fields    --anon 時にハッシュ化するキーの末尾名（部分一致）
  key_format     "grouped"（2つの記録を組みにしたキー形式）か "flat"

--anon: anon_fields に当たるキー要素を SHA-256 先頭8桁に置き換える（匿名化して共有する用）。
終了コード: 差分がなければ 0、差分エントリがあれば 1、入力エラーは 2。
"""
import hashlib
import json
import sys

DEFAULT_PROFILE = {
    "version_field": "version",
    "scopes": None,
    "items_key": "results",
    "key": ["id"],
    "selected": "chosen",
    "rank": "rank",
    "score": "score",
    "counts": [],
    "labels": {"selected": "選択集合", "rank1": "rank1集合",
               "score": "score", "items": "一覧"},
    "anon_fields": ["name"],
    "key_format": "flat",
}


def dig(obj, path):
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def anon(name):
    return "m_" + hashlib.sha256(str(name).encode("utf-8")).hexdigest()[:8]


def item_key(item, profile):
    return tuple(dig(item, p) for p in profile["key"])


def fmt_key(key, profile, anonymize):
    parts = []
    for path, val in zip(profile["key"], key):
        last = path.split(".")[-1]
        if anonymize and any(a in last for a in profile["anon_fields"]):
            parts.append(anon(val))
        else:
            parts.append(str(val).replace("\n", " ")[:24])
    if profile.get("key_format") == "grouped" and len(parts) % 2 == 0 and len(parts) >= 2:
        half = len(parts) // 2
        return (f"a[{' '.join(parts[:half])}] <-> "
                f"b[{' '.join(parts[half:])}]")
    return "[" + " | ".join(parts) + "]"


def scope_items(scope_obj, profile):
    if profile["items_key"] is None:
        return scope_obj if isinstance(scope_obj, list) else []
    items = scope_obj.get(profile["items_key"], []) if isinstance(scope_obj, dict) else []
    return items


def scope_diff(old_scope, new_scope, profile, anonymize):
    lines = []
    labels = profile["labels"]
    old_items = {item_key(p, profile): p for p in scope_items(old_scope, profile)}
    new_items = {item_key(p, profile): p for p in scope_items(new_scope, profile)}

    old_sel = {k for k, p in old_items.items() if dig(p, profile["selected"])}
    new_sel = {k for k, p in new_items.items() if dig(p, profile["selected"])}
    old_r1 = {k for k, p in old_items.items() if dig(p, profile["rank"]) == 1}
    new_r1 = {k for k, p in new_items.items() if dig(p, profile["rank"]) == 1}

    def set_section(title, added, removed):
        lines.append(f"  {title}: 追加 {len(added)} / 削除 {len(removed)}")
        for k in sorted(added, key=lambda x: str(x)):
            lines.append(f"    + {fmt_key(k, profile, anonymize)}")
        for k in sorted(removed, key=lambda x: str(x)):
            lines.append(f"    - {fmt_key(k, profile, anonymize)}")
        return len(added) + len(removed)

    changed = 0
    changed += set_section(labels["selected"], new_sel - old_sel, old_sel - new_sel)
    changed += set_section(labels["rank1"], new_r1 - old_r1, old_r1 - new_r1)

    only_old = set(old_items) - set(new_items)
    only_new = set(new_items) - set(old_items)
    if only_old or only_new:
        changed += len(only_old) + len(only_new)
        lines.append(f"  {labels['items']}自体の出入り: 旧のみ {len(only_old)} / 新のみ {len(only_new)}")

    score_changes = []
    sel_name = profile["selected"].split(".")[-1]
    for k in sorted(set(old_items) & set(new_items), key=lambda x: str(x)):
        o, n = old_items[k], new_items[k]
        ov, nv = dig(o, profile["score"]), dig(n, profile["score"])
        if ov is None or nv is None:
            continue
        if abs(float(ov) - float(nv)) > 1e-12:
            score_changes.append((k, ov, nv, bool(dig(o, profile["selected"])),
                                  bool(dig(n, profile["selected"]))))
    lines.append(f"  {labels['score']}変化: {len(score_changes)} 件")
    for k, ov, nv, oa, na in score_changes:
        lines.append(f"    ~ {fmt_key(k, profile, anonymize)} : {float(ov):.4f} -> {float(nv):.4f} ({sel_name} {oa}->{na})")
    changed += len(score_changes)

    counts = []
    for label, path in profile["counts"]:
        counts.append(f"{label} {dig(old_scope, path)}/{dig(new_scope, path)}")
    if counts:
        lines.append("  件数対照: " + " , ".join(counts))
    return lines, changed


def main(argv):
    profile = dict(DEFAULT_PROFILE)
    rest = list(argv[1:])
    if "--profile" in rest:
        try:
            idx = rest.index("--profile")
            pfile = rest[idx + 1]
            loaded = json.load(open(pfile, encoding="utf-8"))
            profile.update(loaded)
            del rest[idx:idx + 2]
        except Exception as e:
            print(f"プロファイルエラー: {e}")
            return 2
    args = [a for a in rest if not a.startswith("--")]
    anonymize = "--anon" in rest
    as_json = "--json" in rest
    if len(args) != 2:
        print(__doc__)
        return 2
    try:
        old = json.load(open(args[0], encoding="utf-8"))
        new = json.load(open(args[1], encoding="utf-8"))
    except Exception as e:
        print(f"入力エラー: {e}")
        return 2

    vf = profile["version_field"]
    out = [f"版比較集合差分: {old.get(vf)} -> {new.get(vf)}"]
    report = {"old_version": old.get(vf), "new_version": new.get(vf), "scopes": {}}
    total_changed = 0

    scopes = profile["scopes"]
    if scopes is None:
        scope_pairs = [("(全体)", old, new)]
    else:
        scope_pairs = [(s, old.get(s, {}), new.get(s, {})) for s in scopes
                       if s in old or s in new]
    for name, o_scope, n_scope in scope_pairs:
        lines, changed = scope_diff(o_scope, n_scope, profile, anonymize)
        total_changed += changed
        if scopes is not None:
            out.append(f"[{name}]")
        out.extend(lines)
        report["scopes"][name] = {"changed_entries": changed, "lines": lines}
    out.append(f"結論: 集合差分 {'あり' if total_changed else 'なし'}（差分エントリ {total_changed}）")

    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print("\n".join(out))
    return 1 if total_changed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
