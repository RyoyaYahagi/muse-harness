#!/usr/bin/env python3
"""T3 伝言ゲーム対策チェッカー（2000-01-01、本人の指摘で新設）。

使い方：
  t3check.py sent <thread_id> <brief_file>   送信したブリーフがスレッドの user メッセージに原文どおり含まれるか照合
  t3check.py lengths <thread_id>             全メッセージの文字数を出し、橋の上限（200000字）近いものを警告
                                             （上限-500以上: 切り捨て疑い / 上限の7/8以上: 上限接近）
  t3check.py brief <file> [--other]             ブリーフの機械検査。「## 本人の指示原文」
                                             セクション（見出し＋10文字以上の本文）か
                                             例外宣言行（指示原文：なし（理由：…））が
                                             無ければ fail（2000-01-01、本人の決定で追加。
                                             全モデルクラス共通）。--other は <other-model>（<other-model>）宛て用：
                                             英語構造サマリ（## Summary 節）を必須にし、サマリ内の
                                             数値・モダリティ混入を summary_check.py と同じ物差しで検査する
                                             （2000-01-01、other-model ハイブリッド採用の運用化）
  t3check.py brief <file> --strong           strong_model／<provider-b> strong_model 宛て用（2000-01-01、本人の
                                             決定で追加）：強いモデル向けブリーフではプレモータム欄を
                                             送らないため、その検査を外し、必須見出し（目的／制約／
                                             完了条件）の欠落は fail ではなく warn に降格する。
                                             要点ブロック指定の warn も出さない。長さ上限・VM側パス・
                                             screening 等の安全系の fail は --strong でも不変
  t3check.py brief <file> --mid              mid_model／<provider-b> mid_model 宛て用（2000-01-01、
                                             中位仕様）：プレモータム欄を送らないため、その検査
                                             だけを外す。必須見出しの fail と要点ブロック指定の
                                             warn は足場として残す
  t3check.py brief <file> --for-model <model>
                                             宛先モデルから上のフラグを自動選択する（2000-01-01
                                             追加）：<strong-model>／<strong-model> を含むモデルは --strong、<mid-model>／
                                             mid_model は --mid、<other-model> は --other、それ以外
                                             （<light-model>／<other-model> 等）は標準。明示フラグがあればそちらが
                                             優先。フラグの付け忘れ・付け間違いを無くすための入口で、
                                             通常はこちらを使う
  t3check.py review <file> [--version-compare] [--fixture]
                                             レビューブリーフの証跡検査。前提監査・対象 head の
                                             SHA・ CI 終端への言及を必須にし、版比較を主張する
                                             ブリーフには集合差分表（version_compare_diff.py
                                             の出力）の同梱を、fixture 変更には差分の要約を
                                             必須にする（2000-01-01、PR run の
                                             「証跡不足で未判定」往復を受けて機械化）

  t3check.py <provider-b>-brief <file>             Web provider_b ブリーフの機械検査（2000-01-01、
                                             ssh 指定ミスで実便が4回連続停止した事故を受けて
                                             追加）。成立しない ssh 指定（鍵ファイル直接指定・
                                             -F /dev/null・直接IP宛て）、コネクタ名の@メンション、
                                             シェル使用時の接続宣言・疎通確認手順の欠落を fail
                                             にする。provider_b_submit.py（未収録）が送信前に自動実行する

bridges.py 統合（2000-01-01、トークン削減プログラム提案3）：t3 create は
送信前に brief 検査を、create／dispatch は送信後に sent 照合と lengths を、
bridges.py が内部で自動実行する（check_sent／check_lengths を共用）。
手動の CLI も従来どおり使える。手順の正本は BRIEF-PROCEDURES.md §9。
"""
import json
import os
import re
import subprocess
import sys

CAP = 200000  # t3_bridge.py の MAX_TEXT と一致させる（2000-01-01 に 4000→20000、2000-01-01 に 20000→50000、2000-01-01 に 50000→200000 へ引き上げ）


def fetch_messages(thread_id: str) -> list:
    out = subprocess.run(
        ["python3", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "bridges.py"), "t3", "messages", thread_id],
        capture_output=True, text=True,
    )
    raw = out.stdout
    d = json.loads(raw[raw.find("{"):])
    return d.get("messages", [])


def text_of(m: dict) -> str:
    return m.get("text") or m.get("content") or ""


def role_of(m: dict) -> str:
    return m.get("role") or m.get("author") or "?"


# ホスト側 t3_bridge.strip_worker_prompt の鏡像。worker create／dispatch
# では予算宣言行と先頭フロントマターが除去されてから T3 へ送られるため、
# 宣言込みの原文で照合すると全 worker 便で常時 FAIL になる（2000-01-01
# 配管修理）。キー集合と除去規則はホスト側と一致させること（片方だけ
# 変えると照合が再び常時誤報／見逃しになる）。
_WORKER_DECL_KEYS = frozenset({
    "fast_gate_cmd", "full_gate_cmd", "budget_profile",
    "test_edit_allow", "task_type", "wallclock", "retry_index",
    "parent_run_id", "budget_reason",
})
_DECL_LINE_RE = re.compile(r"^([a-z_][a-z0-9_]*)\s*:")


def strip_worker_prompt(text: str) -> str:
    """t3_bridge.strip_worker_prompt と同じ除去を再現する（上記注記）。"""
    lines = text.splitlines(keepends=True)
    if not lines:
        return text
    start = 0
    stripped = False
    if lines[0].lstrip("\ufeff").strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                start = i + 1
                stripped = True
                break
    head = []
    idx = start
    while idx < len(lines):
        line = lines[idx]
        if line.startswith("## "):
            break
        m = _DECL_LINE_RE.match(line.strip())
        if m and m.group(1) in _WORKER_DECL_KEYS:
            stripped = True
            idx += 1
            continue
        head.append(line)
        idx += 1
    if not stripped:
        return text
    cleaned_head = []
    for line in head:
        if not line.strip() and cleaned_head and not cleaned_head[-1].strip():
            continue
        cleaned_head.append(line)
    while cleaned_head and not cleaned_head[0].strip():
        cleaned_head.pop(0)
    return "".join(cleaned_head + lines[idx:])


def check_sent(messages: list, expected_text: str) -> dict:
    """送信後照合の部品：期待した文面が user メッセージに原文どおり
    含まれるか。cmd_sent（CLI）と bridges.py の送信後自動照合が共用する
    （2000-01-01、bridges.py 統合のために切り出し）。

    worker 便は宣言行除去後の本文が実送信文面になるため、原文と
    除去後本文のどちらかが含まれれば合格とする（bare／consult の
    原文そのまま送信も従来どおり合格）。どちらで一致したかは
    matched_form（verbatim／stripped／None）で区別できる。"""
    expected = expected_text.strip()
    stripped = strip_worker_prompt(expected_text).strip()
    users = [text_of(m) for m in messages if role_of(m) == "user"]
    verbatim = any(expected in t for t in users)
    stripped_hit = bool(stripped) and stripped != expected and \
        any(stripped in t for t in users)
    hit = verbatim or stripped_hit
    return {"ok": hit, "verbatim_contained": hit,
            "matched_form": ("verbatim" if verbatim else
                             "stripped" if stripped_hit else None),
            "expected_chars": len(expected),
            "stripped_chars": len(stripped),
            "user_messages": len(users)}


def check_lengths(messages: list) -> dict:
    """上限接近チェックの部品：cmd_lengths（CLI）と bridges.py の送信後
    自動照合が共用する（2000-01-01、bridges.py 統合のために切り出し）。"""
    worst = 0
    for m in messages:
        worst = max(worst, len(text_of(m)))
    return {"ok": worst < CAP - 500,
            "truncation_suspect": worst >= CAP - 500,
            "near_cap": worst >= CAP * 7 // 8,
            "messages": len(messages), "max_chars": worst, "cap": CAP}


def cmd_sent(thread_id: str, brief_file: str) -> int:
    brief = open(brief_file).read()
    msgs = fetch_messages(thread_id)
    r = check_sent(msgs, brief)
    print(f"thread={thread_id[:8]} brief_chars={r['expected_chars']} user_messages={r['user_messages']} verbatim_contained={r['verbatim_contained']}")
    if not r["ok"]:
        print("MISMATCH: ブリーフ原文がスレッド内に見つからない（切り捨て・改変の疑い）")
        return 1
    print("OK: ブリーフは原文どおり届いている")
    return 0


def cmd_lengths(thread_id: str) -> int:
    msgs = fetch_messages(thread_id)
    for i, m in enumerate(msgs):
        n = len(text_of(m))
        flag = ""
        if n >= CAP - 500:
            flag = "  <-- TRUNCATION SUSPECT (near cap)"
        elif n >= CAP * 7 // 8:
            flag = "  <-- NEAR CAP (>=7/8 of cap)"
        print(f"  [{i}] {role_of(m)}: {n} chars{flag}")
    r = check_lengths(msgs)
    print(f"thread={thread_id[:8]} messages={r['messages']} max={r['max_chars']} cap={CAP}")
    return 0 if r["ok"] else 1


def summary_contamination(section: str) -> list:
    """英語構造サマリの混入検査。物差しは ~/workspace/tools/summary_check.py と同一にする。"""
    import importlib.util
    import unicodedata
    spec = importlib.util.spec_from_file_location(
        "summary_check", os.path.join(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))), "summary_check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    norm = unicodedata.normalize("NFKC", section)
    hits = []
    for m in mod.NUM_RE.finditer(norm):
        hits.append(f"数値「{m.group(0)}」")
    for pat in mod.MODALITY_PATTERNS:
        for m in re.finditer(pat, norm, flags=re.IGNORECASE):
            hits.append(f"モダリティ/制約「{m.group(0)}」")
    return hits


def extract_summary_section(lines: list) -> str | None:
    """「## Summary」見出しから次の ## 見出し（または末尾）までを返す。無ければ None。"""
    start = None
    for i, l in enumerate(lines):
        if l.startswith("##") and "Summary" in l:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("##"):
            end = j
            break
    return "\n".join(lines[start:end])


def mode_for_model(model: str) -> str:
    """宛先モデル名から brief 検査のモードを選ぶ（2000-01-01）。

    AGENTS.md のモデルクラス別の指示の厚さに対応する：上位（<strong-model>／<strong-model>）は
    strong、中位（<mid-model>／<mid-model>）は mid、<other-model> は other、それ以外
    （<light-model>／<other-model> 等）は standard。
    """
    m = model.lower()
    if "<frontier-model>" in m or "<strong-model>" in m:
        return "frontier"
    if "strong" in m:
        return "strong"
    if "mid" in m:
        return "mid"
    if "other" in m:
        return "other"
    return "standard"



# --- 予算3帯・調査/編集分離の warn（2000-01-01相談の機械化）-----------
# プロファイルは役割3帯（recon／exec-standard／exec-heavy）で、上限は
# 節約ノブでなくサーキットブレーカー。調査（発散）と編集（収束）の混載、
# 編集項目の詰め込み、低プロファイルでの節約狙いは途中停止→再派遣の
# 埋没コストを生む。意味判定はできないため全て warn 止まりとし、判定は
# 保守的に（明示的な兆候があるときだけ）出す。fail 条件は変えない。
_BUDGET_ALIASES = {"recon": "<light-model>-recon", "exec-standard": "L",
                   "exec-heavy": "XL", "audit": "XL"}
_EDIT_VERB_RE = re.compile(r"実装|修正|編集|書き換え|コード変更|パッチ適用")
_NEG_AFTER_RE = re.compile(r"^(?:は|を)?(?:しない|禁止|不要|対象外|せず)")


def _declared_budget_profile(lines):
    """冒頭（最初の ## より上）の budget_profile 宣言を正規名で返す。"""
    for l in lines:
        if l.startswith("## "):
            break
        m = re.match(r"^\s*budget_profile\s*:\s*(.*?)\s*$", l)
        if m:
            raw = m.group(1).strip().strip("`'\"").strip()
            return _BUDGET_ALIASES.get(raw, raw)
    return None


def _has_edit_signal(body):
    """否定形（修正しない等）を除いた編集系の語があるか。

    「変更」単独は完了条件の定型（条件の変更）に常に出るため数えない。
    """
    for m in _EDIT_VERB_RE.finditer(body):
        if not _NEG_AFTER_RE.match(body[m.end():m.end() + 8]):
            return True
    return False


def _edit_item_estimate(lines):
    """編集項目数の保守的な推定。

    数えるのは (a) やること／作業項目等の節の中の ### 見出し・番号付き・
    トップレベル箇条書き、(b) 手順／実装の節で編集語を含む番号付き行、
    (c) 「項目1」型の番号付き見出し。節をまたいだ合計は二重計上になる
    ため最大値を採る。
    """
    item_sections = ("やること", "作業項目", "実装項目", "対応項目",
                     "変更項目", "タスク")
    step_sections = ("手順", "実装", "作業")
    best = 0
    explicit = len(re.findall(
        r"^#{2,3}\s*(?:項目|タスク|作業)\s*\d+", "\n".join(lines), re.M))
    best = max(best, explicit)
    heading = ""
    counts = {"h3": 0, "num": 0, "num_edit": 0, "bullet": 0}

    def flush():
        nonlocal best
        if any(k in heading for k in item_sections):
            best = max(best, counts["h3"], counts["num"], counts["bullet"])
        elif any(k in heading for k in step_sections):
            # 手順節の小見出しは設計の区分であり項目とは限らないため数えない
            best = max(best, counts["num_edit"])

    for l in lines:
        if l.startswith("## "):
            flush()
            heading = l
            counts = dict.fromkeys(counts, 0)
            continue
        if l.startswith("### "):
            counts["h3"] += 1
        elif re.match(r"^\d+[.)、]\s", l):
            counts["num"] += 1
            if _EDIT_VERB_RE.search(l):
                counts["num_edit"] += 1
        elif re.match(r"^-\s", l):
            counts["bullet"] += 1
    flush()
    return best


def budget_brief_warns(body):
    """3帯・分離まわりの warn 一覧（fail は出さない）。"""
    lines = body.splitlines()
    warns = []
    profile = _declared_budget_profile(lines)
    read_only = "読み取り専用" in body or profile == "<light-model>-recon"
    edit = _has_edit_signal(body) and not read_only

    # 編集項目の詰め込み：1便は密結合1〜3項目まで。
    if edit:
        n_items = _edit_item_estimate(lines)
        if n_items >= 4:
            warns.append(
                f"編集系ブリーフの項目数が多い（推定{n_items}項目）："
                "1便は密結合1〜3項目に絞り、残りは別便へ分割すること。"
                "全調査→一括編集は途中停止で全損になる")

    # 調査と編集の混載：分離宣言・調査結果同梱の明記があれば対象外。
    mixed = re.search(
        r"(?:調査|探索)(?:して|し)(?:から)?(?:修正|実装|編集|変更|直|適用)"
        r"|調べて(?:から)?(?:修正|実装|編集|変更|直|適用)"
        r"|(?:原因|対象箇所|対象|箇所)を(?:特定|調査|確認)して"
        r"(?:修正|実装|編集|変更|直|適用)"
        r"|(?:調査|探索)(?:と|・)(?:修正|実装|編集)"
        r"|(?:調査|探索)[^。\n]{0,20}(?:した上で|の上で)"
        r"[^。\n]{0,10}(?:修正|実装|編集)", body)
    separated = re.search(
        r"調査結果[^。\n]{0,12}(?:同梱|添付|確定|参照|に基づ)"
        r"|調査済み|対象箇所は確定|座標は確定|2段階分離|二段階分離"
        r"|調査と編集は分離|調査便で確定|前段の調査|recon[^。\n]{0,12}結果"
        r"|編集のみ|調査は(?:不要|行わない|しない)", body)
    if mixed and not separated and not read_only:
        warns.append(
            "調査と編集の混載兆候（「調査して修正」型）がある："
            "recon（<light-model>-recon）で対象箇所を確定してから編集便へ渡す"
            "2段階分離にすること。分離済みなら調査結果の同梱・対象確定を"
            "ブリーフに明記すること")

    # exec-heavy（XL）はチェックポイント必須。
    if profile == "XL" and not re.search(
            r"チェックポイント|逐次保存|逐次永続化|進捗追記"
            r"|進捗[^。\n]{0,12}追記|項目ごと[^。\n]{0,16}(?:保存|追記|コミット)"
            r"|適用[^。\n]{0,12}保存[^。\n]{0,12}進捗", body):
        warns.append(
            "exec-heavy（XL）宣言だがチェックポイント指示がない："
            "1項目ごとに適用→保存→進捗追記を指示し、上限75〜80%で"
            "新規探索を止めてハンドオフ出力のみにする"
            "ソフトリミットも明記すること")

    # テスト編集の許可宣言漏れ：追跡済みテスト／ゲートの編集は
    # test_edit_allow 未宣言だと protected_edit で即ソフト停止する
    # （降格後 mid_model 停止59件中10件）。新規 untracked テストは許可
    # 不要だが、意味判定はできないため warn 止まり。
    if edit and "test_edit_allow" not in body and re.search(
            r"テスト|test_[A-Za-z0-9_]+\.py|Tests\.swift|_test\.go"
            r"|\.test\.[jt]sx?\b", body):
        warns.append(
            "テストに触れる編集系ブリーフだが test_edit_allow 宣言が"
            "ない：追跡済みテスト／ゲートを編集するなら冒頭に "
            "test_edit_allow: <glob> を宣言すること（未宣言は "
            "protected_edit で即ソフト停止）。新規テスト追加だけなら"
            "宣言不要")

    # 長時間の待ち（テスト全通過・CI終端・sleepポーリング）：
    # 待ち時間も壁時計に数えられ、L（1500秒）では sleep 560 の
    # テスト待ち中にハード停止→Provider error 143 になった実例が
    # 3連続した（2000-01-01）。wallclock: heavy 宣言（停止弁が
    # 壁時計上限を引き上げる）か XL か、待ち自体を便の外
    # （窓口側の CI 終端監視等）へ切り出す指定が無いと warn。
    long_wait = re.search(
        r"全テスト|テスト全通過|tests/run\.sh|CI全通過|CI\s*終端"
        r"|checks[^。\n]{0,16}(?:待|ポーリング|watch)"
        r"|(?:CI|テスト)[^。\n]{0,16}(?:完了待ち|終端待ち|を待)"
        r"|sleep\s+(?:1[2-9]\d|[2-9]\d\d|\d{4,})\b"
        r"|gh\s+(?:pr\s+checks|run\s+watch)", body)
    wait_covered = (
        profile == "XL"
        or re.search(r"^\s*wallclock\s*:\s*heavy\s*$", body, re.M)
        or re.search(r"待ち(?:は|を)[^。\n]{0,20}(?:窓口|便の外|外部)"
                     r"|窓口側[^。\n]{0,16}(?:監視|CI|終端)"
                     r"|CI終端監視|ci_terminal|終端通知", body))
    if long_wait and not wait_covered:
        warns.append(
            "長時間の待ち（テスト全通過／CI終端／sleepポーリング）の"
            "兆候があるが wallclock: heavy 宣言も XL も待ちの外部化も"
            "ない：待ち時間も壁時計に数えられ、L（1500秒）では"
            "テスト・CI待ち中にハード停止して Provider error になる。"
            "冒頭に wallclock: heavy を宣言する（bridges.py の "
            "--wallclock heavy でも可）か、exec-heavy（XL）にするか、"
            "CI終端監視など窓口側へ待ちを切り出すこと")

    # 監査・全件精読型：作業型と上限の不一致で recon 上限に当たって
    # hard kill された事例がある（2000-01-01、監査型が recon 上限で
    # 2回）。監査型は budget_profile: audit（XL 上限、budget_reason
    # 必須）で作業型を明示するか、読み取りを一括化・分割すること。
    audit_signal = re.search(
        r"監査|全ファイル精読|全件精読|全ファイル(?:を|の)?(?:読|確認|精査)"
        r"|全件(?:を|の)?(?:読|確認|精査|棚卸し)", body)
    if audit_signal and profile != "XL":
        warns.append(
            "監査・全件精読型の兆候があるが audit（XL）宣言がない："
            "作業型と上限が合わないと recon 上限等で途中停止する"
            "（2000-01-01 実例）。冒頭に budget_profile: audit と "
            "budget_reason を宣言する（bridges.py の "
            "--budget-profile audit --budget-reason <理由> でも可）か、"
            "読み取りを一括化・対象分割して上限内に収めること")

    # S/M の編集便：節約目的の低プロファイル検知。
    if edit and profile in ("S", "M"):
        warns.append(
            f"編集系ブリーフで低プロファイル（{profile}）宣言："
            "上限は節約ノブでなくサーキットブレーカー。節約目的で"
            "低く置くと途中停止→再派遣で割高になる。標準は"
            "exec-standard（L）で、本当に小さい便だけ S/M にすること")
    return warns


# dispatch の文字数上限接近の物差し (Stage 2, 2000-01-01)。BRIEF §9
# 「dispatch メッセージは約100K字を超えたら分割する」(131,080字で
# run 開始前に failed、境界は100K〜131K字) を停止側の閾値にする。
# ブリッジ上限 CAP=200,000字の切り捨てとは別物で、こちらが先に効く。
DISPATCH_CHAR_LIMIT = 100000


def vm_path_hits(body: str) -> list:
    """VM 側パス参照の (pattern, 行番号) 一覧。cmd_brief の fail と
    dispatch 軽量ハードブロックが共用する単一の物差し。"""
    patterns = [
        r"~/workspace/", r"~/hooks/", r"~/memory/", r"~/side-chats/",
        r"/home/" + re.escape(os.path.basename(os.path.expanduser("~")))
        + r"/", r"~/MEMORY\.md", r"~/AGENTS\.md", r"~/USER\.md",
        r"~/SOUL\.md", r"~/IDENTITY\.md",
        r"~/PROACTIVE_PREFERENCES\.md",
    ]
    hits = []
    for pat in patterns:
        for m in re.finditer(pat, body):
            hits.append((pat, body[:m.start()].count("\n") + 1))
    return hits


def dispatch_hard_block_reasons(text: str) -> list:
    """dispatch でも停止側にする軽量2点 (Stage 2, 2000-01-01)。

    継続メッセージは全文ブリーフではないため brief 検査全体は
    報告のみのまま。ただし VM 側ローカルパスの混入 (T3 環境に
    無く run が止まる) と文字数上限接近 (100K字超は分割) は
    宛先モデルによらず有害なので、送信前に止める理由を返す。
    """
    reasons = []
    for pat, line in vm_path_hits(text):
        reasons.append(
            f"VM 側パスの参照（{pat}、{line}行目）：T3 の環境には無い。"
            "要点を本文に同梱すること")
    n = len(text)
    if n > DISPATCH_CHAR_LIMIT:
        reasons.append(
            f"文字数上限接近（{n:,}字 > dispatch 目安"
            f"{DISPATCH_CHAR_LIMIT:,}字）：分割して送ること"
            "（BRIEF-PROCEDURES.md §9）")
    return reasons


def cmd_brief(brief_file: str | None = None, other: bool = False,
              strong: bool = False, mid: bool = False,
              frontier: bool = False,
              for_model: str | None = None,
              body: str | None = None) -> int:
    """ブリーフの機械検査：必須セクション（## 見出し）・プレモータム・鮮度ステップ・長さ。

    2000-01-01 の実測：muse.write/edit の入力では 【…】 が黙って消えるため、
    見出しが落ちたブリーフが実際に送られていた。この検査がその検出器。

    strong（<strong-model>／<provider-b> strong_model 宛て、2000-01-01）：プレモータム欄は
    送らない決まりのため検査対象外とし、必須見出しの欠落は fail にせず
    warn に留める（本文最小限のブリーフでは見出し形式自体を前提にしない）。

    mid（<mid-model>／<provider-b> mid_model 宛て、2000-01-01の中位仕様）：
    プレモータム欄は送らないため検査対象外とするが、必須見出しと
    要点ブロックは品質の足場として検査を残す。

    for_model が指定され、明示フラグ（--strong／--mid／--other）が無い場合は、
    mode_for_model でモードを自動選択する。選択結果は出力の先頭に出す。
    """
    if for_model and not (other or strong or mid or frontier):
        selected = mode_for_model(for_model)
        if selected == "frontier":
            frontier = True
        elif selected == "strong":
            strong = True
        elif selected == "mid":
            mid = True
        elif selected == "other":
            other = True
        print(f"for_model={for_model} selected_mode={selected}")
    elif for_model:
        print(f"for_model={for_model} selected_mode=explicit-flag")
    # body 指定時はその本文を検査する。bridges.py は CLI フラグで注入した
    # 予算宣言（--budget-profile／--wallclock）込みの実送信文面を渡す：
    # 注入前の元ファイルを検査すると、指定済み宣言の偽 warn と、注入で
    # 初めて生じる warn（XL チェックポイント漏れ等）の見逃しが起きる
    # （2000-01-01 配管修理）。
    if body is None:
        body = open(brief_file).read()
    lines = body.splitlines()
    fails, warns = [], []

    def has(*words):
        return any(w in body for w in words)

    def has_heading(*words):
        return any(l.startswith("##") and any(w in l for w in words) for l in lines)

    # frontier（<frontier-model>/<strong-model>、2000-01-01 本人の決定）：定型見出し・
    # 完了条件定型・鮮度・Issue・報告形式の検査を外し、逆に定型句の混入と
    # 長さを warn する。指示原文と材料の所在（経路側の装置）と安全系 fail は残す。
    if frontier:
        for pat in ("要点ブロック", "三状態", "プレモータム", "反論枠",
                    "申告:", "申告：", "完了条件の定型"):
            if pat in body:
                warns.append(
                    f"frontier宛てに定型句（「{pat}」）がある：最小限の"
                    "プロンプトに削ること（2000-01-01 本人の決定）")
        if len(body) > 2000:
            warns.append(
                f"frontier宛てブリーフが長い（{len(body)}字 > 目安2,000字）："
                "指示と材料参照だけに削ること")
    # 必須見出しは通常は fail。strong では warn に降格する（上の docstring 参照）。
    heading_sink = warns if strong else fails
    if not frontier and not has_heading("目的"):
        heading_sink.append("「## 目的」見出しがない")
    if not frontier and not has_heading("背景", "前提"):
        # 4要素（目的・背景・制約・完了条件）のうち背景だけ検査が無かった
        # （2000-01-01、機械化の棚卸しで発見）。前提の節で担うブリーフも
        # あるため fail ではなく warn に留める。
        warns.append("「## 背景／前提」見出しがない（4要素の背景に当たる節を確認）")
    if not frontier and not has_heading("制約"):
        heading_sink.append("「## 制約」見出しがない")
    if not frontier and not has_heading("完了条件", "受け入れ条件"):
        heading_sink.append("「## 完了条件／受け入れ条件」見出しがない")
    # 完了条件の定型（2000-01-01、評価・完了条件の設計 v2 の反映。
    # BRIEF-PROCEDURES.md §1「完了条件の定型」が正本）：申告・三状態・
    # 条件変更の記録の3点は、意味の判定ができないため warn 止まり。
    if not frontier and not has("申告"):
        warns.append("完了条件の定型に「申告」（未確認・未実施の列挙）の指定がない")
    if not frontier and not has("正当な停止", "三状態"):
        warns.append("三状態（完了／正当な停止／未完了）への言及がない")
    if not frontier and not has("条件の変更", "完了条件を後から変える", "条件を後から変える"):
        warns.append("完了条件の変更時の記録（変えた内容と理由）への言及がない")
    # 反論枠（2000-01-01、本人の採用。定型の正本は BRIEF-PROCEDURES.md §1
    # 「反論枠の定型」）：企画・大きめの委譲・新しい仕組みの立ち上げでは
    # 作る前に弱点と死角を出させる。対象かどうかの意味判定はできないため、
    # 信号語がある場合だけ発火し、反論枠への言及も例外宣言
    # （反論枠：なし（理由：…））も無ければ warn 止まりとする。
    if not frontier and has("企画", "新しい仕組み", "新規の仕組み", "仕組みの立ち上げ",
           "設計の決定", "大きめの委譲"):
        if not has("反論枠", "どこがまずい", "弱点と死角", "弱点・死角"):
            warns.append(
                "企画・大きめの委譲らしいのに反論枠の指定がない：着手前に"
                "「この企画のどこがまずいと思う？」で弱点と死角を出させ、"
                "潰すか残す理由を1行残す指定を入れること"
                "（対象外なら「反論枠：なし（理由：…）」と宣言すること。"
                "BRIEF-PROCEDURES.md §1「反論枠の定型」）")
    # 本人の指示原文ブロック（2000-01-01、本人の決定で追加。定型の正本は
    # BRIEF-PROCEDURES.md §1）：行きの経路（本人の言葉→窓口のブリーフ）に
    # は意味の機械検査が無いため、本人の文面そのままの欄を必須化し、
    # 欠落だけでも機械で落とす。経路側（第2層）の装置なので strong／mid
    # でも外さない。本人の直接指示が無い便は例外宣言行で代替できる。
    genbun_body = None
    for i, l in enumerate(lines):
        if l.startswith("##") and "本人の指示原文" in l:
            seg = []
            for l2 in lines[i + 1:]:
                if l2.startswith("##"):
                    break
                seg.append(l2)
            genbun_body = "".join(s.strip() for s in seg)
            break
    has_genbun_declaration = re.search(
        r"指示原文\s*[:：]\s*なし\s*（理由\s*[:：]\s*[^）]+）", body)
    if genbun_body is None and not has_genbun_declaration:
        fails.append(
            "「## 本人の指示原文」セクションも例外宣言（指示原文：なし（理由：…））"
            "もない：本人の指示文面をそのまま先頭に置くこと"
            "（BRIEF-PROCEDURES.md §1）")
    elif genbun_body is not None and len(genbun_body) < 10:
        fails.append(
            "「## 本人の指示原文」セクションの本文が短すぎる（10文字未満）："
            "本人の指示文面をそのまま置くこと")
    # 材料の所在の宣言（2000-01-01、本人の決定で追加。定型の正本は
    # BRIEF-PROCEDURES.md §1「軽いブリーフの原則」）：材料はワーカー側の
    # ファイル／スナップショットに置き、ブリーフ本文はパス参照のみで
    # 軽く保つ。同梱が要る場合は理由つきの宣言で代替できる。原文ブロック
    # と同じく経路側（第2層）の装置なので strong／mid でも外さない。
    # material_kind は後段のサイズ warn の出し分けに使う。
    material_kind = None
    m_decl = re.search(r"^材料の所在\s*[:：]\s*(.+)$", body, re.M)
    if m_decl is None:
        fails.append(
            "「材料の所在」の宣言行がない：冒頭に「材料の所在： "
            "<ワーカー側パス>」または「材料の所在： 同梱（理由： …）」を"
            "置くこと（BRIEF-PROCEDURES.md §1「軽いブリーフの原則」）")
    else:
        decl_value = m_decl.group(1).strip()
        if "同梱" in decl_value:
            if "理由" in decl_value:
                material_kind = "embedded"
            else:
                fails.append(
                    "材料の所在が「同梱」だが理由が無い：同梱せざるを得ない"
                    "理由を「材料の所在： 同梱（理由： …）」の形で書くこと")
        elif "/" in decl_value:
            material_kind = "path"
        else:
            fails.append(
                "材料の所在の宣言が解釈できない：ワーカー側のパスか"
                "「同梱（理由： …）」で書くこと")
    # プレモータム欄は 2000-01-01 に全モデルで窓口内化され、どのモデルにも
    # 送らない決まりになったため、欄の有無は検査しない（点検自体は窓口の
    # 内部作業として残る）。参照クラス欄も同日に全モデル窓口内化され、
    # もともと検査対象外。
    if not frontier and not has("git fetch", "origin/main"):
        warns.append("鮮度ステップ（git fetch / origin/main 起点）への言及がない")
    if not frontier and not has("Issue"):
        warns.append("Issue への参照がない")
    if not frontier and not has("報告"):
        warns.append("報告形式の指定がない")
    elif not frontier and not strong and not has("要点ブロック"):
        # 二層フォーマット（2000-01-01 本人採用）：報告の冒頭に要点ブロック
        # （結論・合否・主要数値を固定形式で列挙）を置かせ、窓口はそれを
        # 言い換えず転送する。要点ブロックの指定が無いブリーフは warn。
        warns.append(
            "報告形式に要点ブロックの指定がない"
            "（二層フォーマット：冒頭に要点ブロックを置くよう指定すること）")
    # 長い便への途中関所（2000-01-01、AGENTS.md「委譲ブリーフとプレモータム」節）:
    # 想定所要が2時間以上の便では中間報告を必須項目にする。所要の見積もり自体は
    # 意味的判断のため、検査は「想定所要: 約X時間」の記載がある場合だけ発火し、
    # 2時間以上（120分以上）なのに中間報告（「中間報告」または「進捗報告」）の
    # 指定が無ければ warn する。所要の記載が無いブリーフは対象外（短い便は
    # 所要を書かないため）。「中間報告は不要」のような否定文も拾ってしまう
    # 限界があるため warn 止まり。
    est_minutes = None
    m_est = re.search(r"想定所要\s*[:：]\s*(?:約\s*)?(\d+)\s*時間\s*(\d+)\s*分", body)
    if m_est:
        est_minutes = int(m_est.group(1)) * 60 + int(m_est.group(2))
    else:
        m_est = re.search(r"想定所要\s*[:：]\s*(?:約\s*)?(\d+(?:\.\d+)?)\s*(時間|分)", body)
        if m_est:
            est_minutes = float(m_est.group(1)) * (60 if m_est.group(2) == "時間" else 1)
    if est_minutes is not None and est_minutes >= 120:
        if not has("中間報告", "進捗報告"):
            warns.append(
                f"想定所要が約{est_minutes / 60:g}時間（2時間以上）なのに中間報告の"
                "指定がない：区切りの良い地点で進捗・残件・ループや停滞の兆候を"
                "報告させる項目をブリーフに入れること")
    n = len(body)
    if n > CAP:
        fails.append(f"長すぎる（{n}字 > 送信上限{CAP:,}字）")
    elif n > 6000 and material_kind == "path":
        # 所在がワーカー側パスと宣言されているのに本文が目安を超えるのは、
        # 材料の埋め込み・転記の兆候（2000-01-01追加）。目安6,000字の
        # 根拠は同日の実測：通常ブリーフの中央値 約4,800字（目安はその
        # 1.25倍）、材料埋め込みで厚くなった実例は約19,000字。
        warns.append(
            f"長め（{n}字 > 目安6,000字）：材料の所在はワーカー側パスと"
            "宣言されているのに本文が目安を超えている。材料の埋め込み・"
            "転記の兆候なので、本文はパス参照のみにし、材料は宣言した"
            "所在へ置くこと（BRIEF-PROCEDURES.md §1「軽いブリーフの原則」）")
    elif n > 6000 and material_kind != "embedded":
        warns.append(f"長め（{n}字 > 目安6,000字）")
    # 上位モデル宛てのターン増殖チェック（2000-01-01、<strong-model> 配分の組み直し）。
    # 全件巡回型の指示は、上位モデルの枠消費の主因（実測：11行の再判定に
    # 109ファイル全件確認を指示していた）。意味の判定はできないため warn
    # 止まりとし、初回・大型の正当な全件確認では無視してよい。
    if strong:
        for pat in ("全ファイル", "ツリー全体", "全件確認", "全件を",
                    "全体を巡回", "全ファイルを確認"):
            if pat in body:
                warns.append(
                    f"上位モデル宛てにターン増殖型の指示（「{pat}」）がある："
                    "未変更分は機械証明（sha256／git diff）で済ませ、"
                    "対象を差分に絞れないか確認すること")
    # VM 側パスの参照は fail（2000-01-01、PR 最終確認の停止事故を受けて機械化）。
    # T3 のエージェントは Host 側で動くため VM のパスは存在せず、参照があると
    # 「必須資料が無い」で run が止まる。要点はブリーフ本文への同梱が正しい直し方。
    # リポジトリ相対パス（src/... や .github/...）は対象外。
    for pat, line in vm_path_hits(body):
        fails.append(
            f"VM 側パスの参照（{pat}、{line}行目）：T3 の環境には無い。"
            "要点をブリーフ本文に同梱すること")
    # 個人公開の成果物チェックの発動（2000-01-01、本人の恒常ルール＋機械化）。
    # ブリーフが HF モデル／GitHub リポジトリを参照し、名前空間が信頼リストに
    # 無ければ、点検の証跡参照を必須にする（無ければ fail）。
    # 2000-01-01 の軽量化（本人の決定）：一次点検は mekiki（mekiki: 参照でも可）、
    # screening: は実行・モデル読み込み・mekiki で警告が残ったものに必須。
    # trusted_namespaces.txt は未収録（利用者側で用意。無ければ空集合＝全て未信頼扱い）
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))), "trusted_namespaces.txt")) as fh:
            trusted = {l.strip() for l in fh if l.strip() and not l.startswith("#")}
    except OSError:
        trusted = set()
    refs = set()
    for m in re.finditer(r"huggingface\.co/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", body):
        refs.add((m.group(1), f"hf {m.group(1)}/{m.group(2)}"))
    for m in re.finditer(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", body):
        refs.add((m.group(1), f"github {m.group(1)}/{m.group(2)}"))
    untrusted = sorted({label for ns, label in refs if ns not in trusted})
    if untrusted:
        if re.search(r"screening[:：]", body):
            warns.append(
                "個人公開の成果物を参照（" + "、".join(untrusted) +
                "）。screening 参照あり。人のレビュー（<other-model>＋窓口判定）まで済んでいるか確認すること")
        elif re.search(r"mekiki[:：]", body):
            warns.append(
                "個人公開の成果物を参照（" + "、".join(untrusted) +
                "）。mekiki 参照あり（一次点検）。実行・モデル読み込み・mekiki で"
                "警告が残ったものは screening まで済んでいるか確認すること")
        else:
            fails.append(
                "個人公開の成果物を参照しているが点検の証跡参照がない（" +
                "、".join(untrusted) + "）。一次点検は mekiki で行い結果文書への参照を "
                "mekiki: の形で、実行・モデル読み込み・mekiki で警告が残ったものは "
                "artifact_screen.py の機械チェック＋人のレビューまで行い screening: の"
                "形で、ブリーフに含めること")
    # other-model ハイブリッド（2000-01-01 採用）：<other-model> 宛てブリーフには構造だけの英語サマリを同梱する。
    # サマリは見出し・手順・担当だけ。制約・数値・モダリティは日本語原文にのみ置く。
    # --other 指定時はサマリ節の欠落自体を fail にする。--other なしでも、節があれば混入は検査する。
    # 起点の曖昧さ（2000-01-01、EXP 設計レビュー run の前提監査停止を受けて追加）。
    # 「origin/main（PR の作業ブランチを含む）」のような併記は、main とブランチの
    # どちらが対象かを実行側が判別できず、レビューが起点不一致で止まる。
    if ("origin/main" in body and ("作業ブランチ" in body or "PR #" in body or "PR#" in body)
            and not re.search(r"(?:ブランチ|branch)[\s:：]*[A-Za-z0-9_][A-Za-z0-9_/.-]*", body)
            and not re.search(r"origin/(?!main\b)[A-Za-z0-9_/.-]+", body)):
        warns.append(
            "起点が origin/main と作業ブランチの併記で曖昧：対象ブランチ名か"
            "先端 SHA で固定すること（EXP レビュー run の停止事由）")
    # レビュー結果の参照（2000-01-01、EXP 前提確定 run の停止を受けて追加）。
    # レビュー run の報告は T3 のメッセージにしか無く repo には存在しない。
    # 同梱せずに「読み直せ」と参照すると、実在しない資料として run が止まる。
    # ただし Issue／PR のコメントとして記録がある場合は、そちらが一次記録として
    # 読めるため対象外（<app> 系の再レビューブリーフが該当する）。所在の
    # 示し方は、レビューコメントへの言及、コメント ID、指摘内容そのものの引用、
    # 読み直し行での Issue／PR 番号のいずれか。無関係な箇所の PR 番号（起点の
    # ブランチ指定など）は所在の提示にならないため数えない。
    has_locator = (
        "レビューコメント" in body
        or re.search(r"コメント[^0-9]{0,4}\d{6,}", body)
        or re.search(r"レビューの指摘\)?\s*[:：]\s*.{20,}", body)
        or any(re.search(r"(Issue|PR)\s*#\d+", l) and ("レビュー" in l or "読み直" in l)
               for l in lines))
    if (re.search(r"レビュー\s*run\s*#?\d", body) or "レビューの指摘" in body) \
            and re.search(r"読み直", body) and "同梱" not in body and not has_locator:
        fails.append(
            "レビュー run の報告を参照しているが、同梱も Issue／PR の記録への参照もない："
            "レビュー結果は repo に無い。指摘の全文をブリーフ本文に同梱すること")
    # 前提の件数の出典（2000-01-01、EXP 復旧 run の前提食い違いを受けて追加）。
    # 処理済み件数などの前提を進捗メッセージから作ると実物とずれ、照合で run が止まる。
    # 前提の数値には、根拠となる実物（マニフェスト・封印物・ハッシュ）への言及を求める。
    count_pat = re.compile(r"約\s*\d+\s*件|\d+\s*件まで(完了|処理|到達)")
    source_markers = ("照合", "マニフェスト", "封印", "監査", "出典")
    for line in lines:
        if count_pat.search(line) and not re.search(r"[0-9a-f]{40}", line) \
                and not any(w in line for w in source_markers):
            warns.append(
                "前提の件数に実物の出典（照合記録・ハッシュ等）への言及がない："
                "進捗メッセージではなく実物から前提を作ること")
            break
    # UI／モーション参考サイトの同梱（2000-01-01、本人の指示で恒常ルール化＋機械化。
    # 同日に D3 Motion Resources を3件目として追加）。
    # UI／UX を作るブリーフでは、参考サイト3件（DesignBookmark Motion＝コンポーネント
    # 単位、モーションリファレンス＝動き・イージング単位、D3 Motion Resources＝完成形の
    # アニメーション付きコンポーネント単位）と選定メモの要点を、実装ブリーフ本文へ
    # 同梱するのが正本ルール（AGENTS.md）。同梱は窓口の着火に残っていたため、UI 系の
    # 語を含むブリーフで3 URL が無ければ fail にする。UI に触れるが選定が不要な
    # ブリーフ（純粋なロジック変更等）は「モーション参考: 対象外（理由）」の宣言で
    # 対象外にできる（screening: と同じマーカー方式）。
    ui_signals = ("モーション", "アニメーション", "イージング", "コンポーネント",
                  "レイアウト", "画面", "UI／UX", "UI")
    motion_urls = ("designbookmark.com/motion", "motion-reference.takayustudio.jp",
                   "d3motion.pro/resources")
    if any(s in body for s in ui_signals):
        missing_urls = [u for u in motion_urls if u not in body]
        if not missing_urls:
            pass
        elif re.search(r"モーション参考[:：]\s*対象外", body):
            warns.append(
                "UI 系の語を含むがモーション参考は対象外の宣言あり。"
                "宣言の理由が妥当か確認すること")
        else:
            fails.append(
                "UI 系の語を含むブリーフだが、モーション参考サイトの同梱が不足（"
                "不足: " + "、".join(missing_urls) + "）。"
                "3サイトと選定メモの要点をブリーフ本文に同梱すること。"
                "選定が不要な作業なら「モーション参考: 対象外（理由）」と明記すること")
    # 曖昧語の走査（2000-01-01、具体化チェックシート A面の機械化）。
    # チェックシート（具体化チェックシート（未収録）の置き場/
    # concretization-checklist-2000-01-01.md）の D リスト（種）を走査し、
    # 曖昧語が一番大事な意味を担ったまま置かれていないか目視確認を促す。
    # 意味の判定はできないため warn 止まり。語は実際にズレを起こしたものを
    # チェックシート側で育てる前提で、ここは種リストの複製を持つ。
    vague_words = ("ちゃんと", "適切に", "早めに", "しっかり", "課題", "影響",
                   "対応", "改善", "最適", "十分", "必要に応じて")
    vague_hits = []
    for w in vague_words:
        c = body.count(w)
        if c:
            vague_hits.append(f"{w}×{c}")
    if vague_hits:
        warns.append(
            "曖昧語の出現（" + "、".join(vague_hits) + "）："
            "一番大事な意味を担ったまま置かれていないか確認すること"
            "（具体化チェックシート A面）")
    warns.extend(budget_brief_warns(body))
    section = extract_summary_section(lines)
    if section is not None:
        hits = summary_contamination(section)
        for h in hits:
            fails.append(
                f"英語構造サマリに混入（{h}）：サマリに置いてよいのは構造だけ。"
                "制約・数値・モダリティは日本語原文へ寄せること")
        if not hits:
            warns.append("英語構造サマリあり（混入なし）")
    elif other:
        fails.append(
            "<other-model> 宛て（--other）だが英語構造サマリ（## Summary 節）がない。"
            "構造だけの英語サマリを同梱すること（other-model ハイブリッド運用）")
    for w in warns:
        print(f"WARN: {w}")
    for f in fails:
        print(f"FAIL: {f}")
    print(f"brief_chars={n} fails={len(fails)} warns={len(warns)}")
    print("限界: 形式と語の走査のみ。意味の判定（前提の正しさ・解釈の妥当さ）はしない")
    return 1 if fails else 0


def check_provider_b_brief(body: str) -> tuple:
    """Web provider_b ブリーフの ssh 指定・シェル接続宣言の機械検査（2000-01-01）。

    発端は <app> 実便の4回連続停止：ブリーフの ssh 指定
    （-F /dev/null ＋鍵ファイル直接指定＋直接IP）が provider_b のシェル実行
    環境（コンテナ）では成立せず、モデルが「host shell connector が
    アタッチされていない」と誤判定して停止した。正しい経路はコンテナ内
    SSH 設定の中継経由（ssh host-alias 等のエイリアス形）。あわせて
    @host shell connector の@メンションはブリッジ投入時に貼り付け
    不一致で送信自体がされなかった実測があるため fail にする。

    シェル使用の兆候（コネクタ名・シェル接続・ssh 指定）があるブリーフ
    には、修正形の3点（接続済みの宣言、hostname による疎通確認、
    試さずに停止しない旨）を必須にする。シェルを使わない調査ブリーフは
    対象外。provider_b_submit.py（未収録）が送信前に自動実行し、fail なら送らない。
    """
    fails, warns = [], []
    # 10体起動の明記（2000-01-01）：書かないと単体で進む便がある。
    # 簡単なタスクは「サブエージェント不要」と明記すれば対象外。
    if "サブエージェント不要" not in body and not (
            "サブエージェント" in body and "10" in body):
        fails.append(
            "サブエージェント10体起動の指定がない：冒頭に「サブエージェント"
            "10体を原則フル起動すること。対象が10未満なら観点分割や反証枠の"
            "増員で10体に揃えること」を明記すること。簡単なタスクで不要な"
            "場合は「サブエージェント不要」と明記すること")
    if re.search(r"@host (shell|readonly) connector", body):
        fails.append(
            "コネクタ名に@メンション（@host connector …）がある："
            "ブリッジ投入時に貼り付け不一致で送信自体がされない。"
            "@なしで「host shell connector」と書くこと")
    ssh_segments = re.findall(r"\bssh\b[^\n`]*", body)
    for seg in ssh_segments:
        if re.search(r"(?:^|\s)-i\s+\S+", seg):
            fails.append(
                "ssh の鍵ファイル直接指定（-i …）がある：<provider-b> のシェル"
                "実行環境にはその鍵が無く成立しない。コンテナ内 SSH 設定の"
                "中継経由エイリアス形（ssh host-alias 等）で書くこと")
        if "-F /dev/null" in seg or "-F/dev/null" in seg:
            fails.append(
                "ssh の -F /dev/null がある：中継経由の設定を読まなくなり"
                "成立しない。エイリアス形（ssh host-alias 等）で書くこと")
        if re.search(r"@\d{1,3}(?:\.\d{1,3}){3}\b", seg):
            fails.append(
                "ssh の直接IP宛て指定がある：<provider-b> のシェル実行環境から"
                "直接IPでは届かない。中継経由エイリアス形"
                "（ssh host-alias 等）で書くこと")
    shell_signal = (
        "host shell connector" in body or "シェル接続" in body
        or "Host のシェル" in body or bool(ssh_segments))
    if shell_signal:
        if "host shell connector" not in body or not any(
                w in body for w in ("接続されている", "接続済み",
                                    "アタッチされている")):
            fails.append(
                "シェル使用ブリーフだが接続宣言がない：冒頭に「このセッション"
                "には host shell connector が接続されている」と@なしで"
                "明記すること（BRIEF-PROCEDURES.md §1）")
        if "hostname" not in body:
            fails.append(
                "シェル使用ブリーフだが疎通確認手順がない：親エージェントが"
                "最初に hostname と接続先の疎通コマンドを実際に実行して"
                "確認してから分担するよう書くこと")
        if ("サブエージェント" in body or "10体" in body) and (
                "遅延ツール" not in body):
            fails.append(
                "シェル使用＋サブエージェント分担のブリーフだが遅延ツールの"
                "指定がない：サブエージェントは初期ツール一覧に host shell "
                "connector が無く、遅延ツール（deferred tools）一覧から"
                "展開して使う必要がある（2000-01-01実測）。「サブエージェントは"
                "遅延ツールから host shell connector を展開して使うこと。初期"
                "一覧に無いことを理由に使えないと判断しないこと」を明記すること")
        if ("サブエージェント" in body or "10体" in body) and not (
                "hostname" in body and "報告" in body
                and ("着手前" in body or "最初に" in body)):
            fails.append(
                "シェル使用＋サブエージェント分担のブリーフだが着手前実証の"
                "指定がない：各サブエージェントに本作業の着手前に hostname を"
                "1回実行して結果を親へ報告させ、実行できなかった体は分担から"
                "外して親が肩代わりするよう明記すること（書くだけでは展開の"
                "保証にならないため、実証で担保する）")
        if "試さずに停止しない" not in body and not (
                "判断する前に" in body and "試す" in body):
            fails.append(
                "シェル使用ブリーフだが誤判定防止の指定がない："
                "「アタッチされていないと判断する前に必ず試すこと。"
                "試さずに停止しないこと」を明記すること")
    return fails, warns


def cmd_provider_b_brief(brief_file: str) -> int:
    body = open(brief_file).read()
    fails, warns = check_provider_b_brief(body)
    for w in warns:
        print(f"WARN: {w}")
    for f in fails:
        print(f"FAIL: {f}")
    print(f"provider_b_brief_chars={len(body)} fails={len(fails)} warns={len(warns)}")
    return 1 if fails else 0


REPO_FILES = {}  # path -> text のキャッシュ（GitHub main から取得）


def repo_file_text(path):
    """<app> リポジトリのファイルを GitHub コネクタ経由で main から取る。"""
    if path in REPO_FILES:
        return REPO_FILES[path]
    import subprocess
    args = json.dumps({"owner": "<your-github-id>", "repo": "<app>",
                       "path": path, "ref": "main"})
    out = subprocess.run(
        [os.environ.get("GITHUB_CLI_BIN", "github"), "call-read-tool",
         "--name", "get_file_contents", "--arguments-json", args],
        capture_output=True, text=True, timeout=120).stdout
    text = None
    try:
        d = json.loads(out[out.find("{"):])
        for c in d["result"]["content"]:
            if c.get("type") == "resource":
                text = c["resource"]["text"]
    except Exception:
        text = None
    REPO_FILES[path] = text
    return text


def cmd_issue(issue_file: str) -> int:
    """Issue 下書きの機械検査：事実／推定／目的の節、事実への根拠と引用の実在照合。"""
    import re
    import os
    body = open(issue_file).read()
    lines = body.splitlines()
    fails, warns = [], []

    def section_lines(name):
        out, on = [], False
        for l in lines:
            if l.startswith("## "):
                on = name in l
                continue
            if on:
                out.append(l)
        return out

    facts = section_lines("検証済みの事実")
    if not facts:
        fails.append("「## 検証済みの事実」の節がない")
    if not section_lines("推定"):
        fails.append("「## 推定」の節がない")
    if not section_lines("目的"):
        fails.append("「## 目的」の節がない")

    checked = 0
    for l in facts:
        s = l.strip()
        if not s.startswith("- "):
            continue
        m = re.search(r"根拠[:：]\s*`?([^\s`、，。]+)", s)
        if not m:
            fails.append(f"根拠（根拠： パス の形式）がない事実： {s[:60]}")
            continue
        q = re.search(r"「([^」]{4,})」", s)
        if not q:
            fails.append(f"根拠の引用（「…」）がない事実： {s[:60]}")
            continue
        path, snippet = m.group(1), q.group(1)
        text = None
        if os.path.exists(path):
            text = open(path, errors="ignore").read()
        elif "/" in path and "." in path.rsplit("/", 1)[-1]:
            text = repo_file_text(path)
        if text is None:
            warns.append(f"根拠先を読めず未照合： {path}")
        elif snippet not in text:
            fails.append(f"根拠の引用が実物に存在しない： {path} の「{snippet[:30]}」")
        else:
            checked += 1
    for f in fails:
        print(f"FAIL: {f}")
    for w in warns:
        print(f"WARN: {w}")
    print(f"facts_checked={checked} fails={len(fails)} warns={len(warns)}")
    return 1 if fails else 0


def cmd_audit(issue_file: str, report_file: str) -> int:
    """前提監査のカバレッジ照合：Issue の前提IDが監査報告に全て現れるか。"""
    import re
    issue = open(issue_file).read()
    report = open(report_file).read()
    ids = sorted(set(re.findall(r"F\d+", issue)))
    missing = [i for i in ids if i not in report]
    if not ids:
        print("WARN: Issue に前提ID（F1, F2, ...）が見つからない")
        return 0
    for i in missing:
        print(f"FAIL: 前提 {i} が監査報告に現れていない")
    print(f"premises={len(ids)} missing={len(missing)}")
    return 1 if missing else 0


def cmd_review(brief_file: str, version_compare: bool = False, fixture: bool = False) -> int:
    """レビューブリーフの証跡検査：レビュアー（<other-model> 等）が1回で判定できる証跡が
    ブリーフに揃っているかを機械で確認する。

    発端は PR の <other-model> レビュー run（2000-01-01）：版比較の主張に対して
    件数だけが証跡で、ペア集合が無かったため「版比較の整合」が未判定になり、
    窓口が集合比較を機械的に作って run を出し直す往復になった。
    数えられる証跡はスクリプトが先に作り、ブリーフへ同梱してから派遣する。
    この検査は証跡の「有無」だけを見る。証跡の正しさは生成スクリプトと
    レビュアーの読みが担保する。
    """
    body = open(brief_file).read()
    fails, warns = [], []

    if "前提監査" not in body:
        fails.append("前提監査への言及がない（レビューブリーフには前提監査を必須とする）")
    if not re.search(r"\b[0-9a-f]{40}\b", body):
        fails.append("対象 head の SHA（40桁 hex）が本文にない")
    if "CI" not in body:
        warns.append("CI への言及がない（派遣は対象 head の CI 終端後が前提）")
    elif not any(w in body for w in ("終端", "完了", "success", "SUCCESS")):
        warns.append("CI の終端・完了状態への言及がない")
    if "報告" not in body:
        warns.append("報告形式の指定がない")

    if version_compare:
        # version_compare_diff.py の出力の署名（集合差分の表）が同梱されているか
        sig = ["auto集合", "rank1集合", "追加", "削除"]
        missing = [s for s in sig if s not in body]
        if missing:
            fails.append(
                "版比較の証跡（集合差分表）が不足： " + "・".join(missing)
                + " が本文にない。version_compare_diff.py の出力を「## 証跡」節へ同梱すること")
        if "件数対照" not in body:
            warns.append("集合差分表の件数対照行が見当たらない（出力の貼り漏れの疑い）")

    if fixture:
        if "fixture" not in body.lower():
            fails.append("fixture 変更の差分要約がない（--fixture 指定時）")
        elif not any(w in body for w in ("差分", "diff")):
            fails.append("fixture の差分（何がどう変わったか）への言及がない")

    for f in fails:
        print(f"FAIL: {f}")
    for w in warns:
        print(f"WARN: {w}")
    print(f"review_chars={len(body)} fails={len(fails)} warns={len(warns)}")
    return 1 if fails else 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "sent" and len(sys.argv) == 4:
        sys.exit(cmd_sent(sys.argv[2], sys.argv[3]))
    if len(sys.argv) >= 2 and sys.argv[1] == "lengths" and len(sys.argv) == 3:
        sys.exit(cmd_lengths(sys.argv[2]))
    if len(sys.argv) >= 2 and sys.argv[1] == "brief" and len(sys.argv) in (3, 4, 5):
        _flags = sys.argv[3:]
        _for_model = None
        if "--for-model" in _flags:
            _i = _flags.index("--for-model")
            if _i + 1 < len(_flags):
                _for_model = _flags[_i + 1]
        sys.exit(cmd_brief(sys.argv[2], other="--other" in _flags,
                           strong="--strong" in _flags,
                           mid="--mid" in _flags,
                           frontier="--frontier" in _flags,
                           for_model=_for_model))
    if len(sys.argv) >= 2 and sys.argv[1] == "<provider-b>-brief" and len(sys.argv) == 3:
        sys.exit(cmd_provider_b_brief(sys.argv[2]))
    if len(sys.argv) >= 2 and sys.argv[1] == "issue" and len(sys.argv) == 3:
        sys.exit(cmd_issue(sys.argv[2]))
    if len(sys.argv) >= 2 and sys.argv[1] == "audit" and len(sys.argv) == 4:
        sys.exit(cmd_audit(sys.argv[2], sys.argv[3]))
    if len(sys.argv) >= 2 and sys.argv[1] == "review" and len(sys.argv) >= 3:
        sys.exit(cmd_review(sys.argv[2],
                            version_compare="--version-compare" in sys.argv[3:],
                            fixture="--fixture" in sys.argv[3:]))
    print(__doc__)
    sys.exit(2)

