#!/usr/bin/env python3
"""watch_ack.py — T3 監視の ack 台帳。

使い方:
  watch_ack.py register <thread_id> <label> [--cohort <cid>] [--expected-n <N>]
               [--origin <chat_id|main>] [--delivery-mode <mode>]
               [--run-key <key>]
                                              監視対象を台帳に登録する。cohort は
                                              並走させる便の束（合流の可視化用）、
                                              origin／delivery-mode は回収の届き先
                                              （発生元チャットと通知の種別）の記録で、
                                              省略時は origin=main、
                                              delivery-mode=user_waiting。
                                              --run-key は派遣1回ごとの冪等鍵
                                              （bridges.py が自動登録で付ける）で、
                                              同じ鍵の再登録は何も変えずに成功する
                                              （ack・wake 状態を巻き戻さない）
  watch_ack.py ack <thread_id> [--ordinal N --run-count M]
               [--trigger <hook_wake|user_ask|proactive_check>] [--force]
                                              完了報告を処理済みにし、再 wake を止める。
                                              検証ゲート（2000-01-01追加、第4弾手当て）:
                                              最新 run が終端でなければ ack を拒否する
                                              （状態を確認できない場合も拒否）。
                                              --force で従来どおり無条件に通せる。
                                              ordinal／run-count が渡されても状態
                                              確認の照会は行い、渡された値は記録値
                                              として優先する。ack の契機は
                                              ack_trigger として台帳に記録する
                                              （省略時は proactive_check）
  watch_ack.py is-acked <thread_id>           ack 済みなら終了コード 0、未 ack なら 1（監視スクリプト用）
  watch_ack.py list                           台帳の状態を表示する
  watch_ack.py check <thread_id>              再登録後の検証を一括で行う（2000-01-01追加）：
                                              台帳が未 ack で登録済みか、ack ファイルが残って
                                              いないか（retiring 事故の直接原因）、フック定義が
                                              enabled か、を機械的に確認し、問題があれば
                                              終了コード 1 で理由を出す。enable 操作自体は
                                              ランタイムの hooks.enable が正で、本コマンドは
                                              定義ファイルの enabled を読んで検証する
  watch_ack.py due [--dry-run] [--wait N]     未 ack エントリと ack 済みエントリの継続 run を
                                              一括ポーリングし、終端状態になった run の
                                              wake 対象を JSON で出す
                                              （2000-01-01追加。常駐フック t3-watch-dispatcher
                                              用の単一ディスパッチャ。従来の個別監視フック
                                              方式と並走でき、ack が来るまで10分間隔で再
                                              wake、完了検知から6時間で final を出して
                                              引退する。state の更新は dry-run ではしない）
                                              wake 対象には最終報告の要点抜粋
                                              （last_report、3KB上限。HUMAN_DIRECT／
                                              要点／結論節を優先抽出）と全文保存先
                                              last_report_path・report_chars・
                                              report_truncated を同梱する
                                              （2000-01-01 I/O境界スライサー）。run が
                                              存在しないまま30分以上経ったエントリは
                                              ゴーストとして印を付け、照会対象から外して
                                              ghost_detected で1回だけ通知する
                                              状態照会は bridges.py t3 runs-batch の
                                              一括取得（50件ごと）が既定で、失敗した
                                              チャンクは従来の個別照会へ倒し、その旨を
                                              query_fallback で出す。UUID 形式でない
                                              thread_id はバッチ／ポールに送ると
                                              サーバー側が全体を 400 で返すため照会
                                              対象から外し、skipped_non_uuid で出す。
                                              --wait N はロングポールモード: バッチで
                                              未終端だったもののうち、現 ordinal に
                                              ついてまだ wake していないものだけを
                                              bridges.py t3 poll で最大 N 秒待ち、
                                              終端したら即 wake 対象にする
                                              （2000-01-01追加、第2手）
                                              ack 済みでも acked_ordinal より新しい
                                              終端 run（継続 run）は due に入れる
                                              （2000-01-01追加、第3手）。ack 済みで
                                              acked_ordinal が無い旧形式エントリと、
                                              continued_excluded 付きエントリは
                                              安全側に従来どおり対象外とする
                                              台帳に cohort 登録がある場合は、出力に
                                              cohorts（束ごとの total／acked／
                                              remaining／expected_n）を含める

台帳: ~/hooks/state/watch-ledger.json
ack フラグ: ~/hooks/state/ack-<thread_id>（監視スクリプトがこれを見て止まる）

排他（2000-01-01追加）: 台帳の読み→変更→保存は fcntl.flock の排他ロック
（watch-ledger.json.lock）の中で行い、保存用 tmp はプロセス固有名にする。
従来は共有 tmp の置き換え競合で並行 ack が FileNotFoundError になり、
ordinal 更新が last-writer-wins で失われていた。読み取り専用コマンド
（list / is-acked / check）は os.replace の原子性で足りるためロックしない。
ネットワーク呼び出し（latest_run）はロックの外で行う。
"""
import concurrent.futures
import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

STATE_DIR = os.path.expanduser("~/hooks/state")
LEDGER = os.path.join(STATE_DIR, "watch-ledger.json")
LOCK_PATH = LEDGER + ".lock"
BRIDGES = os.path.expanduser("~/workspace/tools/bridges/bridges.py")
# 終端ステータスの集合は Host 側 t3_bridge の TERMINAL_RUN_STATUSES と
# 一致させる（2000-01-01、第4弾手当て）。interrupted／rolled_back を欠くと、
# その状態で終わった run が due で永遠に未終端扱いになり、ack ゲートでも
# 正当な ack を拒否してしまう。"canceled" は表記揺れの受け皿として残す。
TERMINAL = ("completed", "failed", "cancelled", "canceled",
            "interrupted", "rolled_back")
TRIGGERS = ("hook_wake", "user_ask", "proactive_check")
DELIVERY_MODES = ("user_waiting", "pipeline_internal", "milestone_only")
REWAKE_SECS = 600
# waiter 起動忘れ催促（2000-01-01、本人の指示「じゃあそれで」）:
# bridges.py が waiter_cmd を発行してから NUDGE_AFTER_SECS 経っても
# 前景 waiter の lease／配送記録が無ければ、due の出力に waiter_nudges
# として載せ、ディスパッチャ経由で派遣元チャットへ催促する。第1層の
# 利点（中継 LLM なし・即時）を保ったまま「起動を飛ばす」穴を塞ぐ形で、
# Host 常駐移行は配送経路が VM 内のみのため見送った経緯がある。
# 催促は同じ発行につき最大 NUDGE_MAX 回、NUDGE_REPEAT_SECS 間隔。
# 発行から NUDGE_MAX_AGE_SECS を過ぎた便は催促しない（第2層が受ける）。
NUDGE_AFTER_SECS = 180
NUDGE_REPEAT_SECS = 600
NUDGE_MAX = 3
NUDGE_MAX_AGE_SECS = 6 * 3600
# 冪等鍵は直近分だけ持てばよい（同じ派遣の再実行を弾く目的）。台帳の肥大防止。
RUN_KEYS_KEEP = 20
GIVE_UP_SECS = 6 * 3600
GHOST_SECS = 30 * 60
# I/O 境界スライサー (2000-01-01): 長命 root (入力の 57%) の文脈へ
# 報告原文を生流入させないため、wake / handoff / collect の stdout に
# 載せるのは要点抜粋 3KB までとし、全文は常にファイルへ保存して
# パスと文字数・切り捨て有無だけを添える。判断級の原文確認は
# ファイルの必要行レンジ読み (または collect --full) で行う。
# 旧仕様 (12KB まで全文同梱、超過時は先頭 1KB) はこの上限へ置換。
REPORT_SLICE_BYTES = 3 * 1024
REPORT_INLINE_LIMIT = REPORT_SLICE_BYTES  # 旧名の互換エイリアス
# バッチ取得の上限はサーバー側の仕様（1〜50件）。UUID 形式でない ID を
# 1件でも混ぜるとバッチ全体が 400 になるため、照会前に形式で振り分ける。
BATCH_SIZE = 50
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def latest_run(tid):
    """(ordinal, run_count, status) of the thread's latest run, or Nones."""
    try:
        out = subprocess.run(["python3", BRIDGES, "t3", "runs", tid],
                             capture_output=True, text=True, timeout=60).stdout
        d = json.loads(out[out.find("{"):])
        latest = d.get("latest") or {}
        return latest.get("ordinal"), d.get("run_count"), latest.get("status")
    except Exception:
        return None, None, None


LAST_BRIDGES_ERROR = None


def _bridges_json(args, timeout):
    """bridges.py の JSON 出力を dict で返す。失敗時は None。

    失敗理由は LAST_BRIDGES_ERROR に残す。理由が無いと poll 失敗で
    諦めた便（fastpath_failed）の原因が後から切り分けられない
    （2000-01-01 日次確認の failed 1件がこれ）。
    """
    global LAST_BRIDGES_ERROR
    try:
        proc = subprocess.run(["python3", BRIDGES] + args,
                              capture_output=True, text=True,
                              timeout=timeout)
        result = json.loads(proc.stdout[proc.stdout.find("{"):])
        LAST_BRIDGES_ERROR = None
        return result
    except Exception as exc:
        LAST_BRIDGES_ERROR = f"{type(exc).__name__}: {exc}"[:500]
        return None


def fetch_all_runs(tids):
    """tid -> (ordinal, run_count, status) と、個別照会へ倒したか否か。

    バッチが失敗したチャンクだけ個別照会へ倒す。バッチ応答に現れ
    なかった ID は判定不能として None 埋めにし、終端ともゴースト
    とも扱わない。
    """
    results = {}
    fallback = False
    for i in range(0, len(tids), BATCH_SIZE):
        chunk = tids[i:i + BATCH_SIZE]
        d = _bridges_json(["t3", "runs-batch"] + chunk, timeout=120)
        rows = d.get("threads") if isinstance(d, dict) else None
        if not isinstance(rows, list):
            fallback = True
            for tid in chunk:
                results[tid] = latest_run(tid)
            continue
        seen = set()
        for row in rows:
            latest = row.get("latest") or {}
            results[row["thread_id"]] = (latest.get("ordinal"),
                                         row.get("run_count"),
                                         latest.get("status"))
            seen.add(row["thread_id"])
        for tid in chunk:
            if tid not in seen:
                results[tid] = (None, None, None)
    return results, fallback


def fetch_poll(pairs, wait_secs):
    """bridges.py t3 poll の応答 dict。失敗時は None。

    pairs は (thread_id, known_ordinal) の列。--last-report を付け、
    終端したスレッドには最終報告が付いて返る。
    """
    args = ["t3", "poll"] + [f"{tid}:{ordinal}" for tid, ordinal in pairs]
    args += ["--wait", str(wait_secs), "--last-report"]
    return _bridges_json(args, timeout=wait_secs + 120)


def extract_last_report(messages):
    """最新 run に属する末尾の assistant 発言群を1つの文字列にする。

    run は user 発言から始まるため、末尾から遡って最初に user 発言へ
    ぶつかるまでの assistant 発言群が最新 run の発言群になる。
    """
    tail = []
    for m in reversed(messages):
        if m.get("role") != "assistant":
            if tail:
                break
            continue
        tail.append(m.get("text") or "")
    tail.reverse()
    return "\n\n".join(t for t in tail if t)


def fetch_last_report(tid):
    """スレッドの最終報告原文。取得できなければ None（同梱なしで wake する）。"""
    try:
        out = subprocess.run(["python3", BRIDGES, "t3", "messages", tid],
                             capture_output=True, text=True, timeout=60).stdout
        d = json.loads(out[out.find("{"):])
        return extract_last_report(d.get("messages") or []) or None
    except Exception:
        return None


def _section(text, keywords):
    """見出しに keywords のどれかを含む節 (見出し行〜次の見出し直前)。"""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("#") and any(k in line for k in keywords):
            seg = [line]
            for nxt in lines[i + 1:]:
                if nxt.startswith("#"):
                    break
                seg.append(nxt)
            body = "\n".join(seg).strip()
            if len(body) > len(line.strip()):
                return body
    return None


def slice_report(text, limit_bytes=REPORT_SLICE_BYTES):
    """報告原文から stdout 用の要点抜粋 (上限 limit_bytes) を切り出す。

    優先順: HUMAN_DIRECT ブロック (相談便の結論部) > 要点ブロック節 >
    結論節 > 先頭。全文が上限以下ならそのまま (kind=full)。
    返り値の truncated は「抜粋が全文より短い」ことだけを意味し、
    原文自体の切り捨て疑い (lengths 検査) とは別物。
    """
    data = text.encode("utf-8")
    base = {"report_chars": len(text), "report_bytes": len(data)}
    if len(data) <= limit_bytes:
        return {**base, "excerpt": text, "excerpt_kind": "full",
                "excerpt_bytes": len(data), "truncated": False}
    excerpt, kind = None, "head"
    m = re.search(r"<!--\s*HUMAN_DIRECT_START\s*-->(.*?)"
                  r"<!--\s*HUMAN_DIRECT_END\s*-->", text, re.S)
    if m and m.group(1).strip():
        excerpt, kind = m.group(1).strip(), "human_direct"
    if excerpt is None:
        excerpt = _section(text, ("要点",))
        kind = "yoten" if excerpt else kind
    if excerpt is None:
        excerpt = _section(text, ("結論",))
        kind = "conclusion" if excerpt else kind
    if excerpt is None:
        excerpt = text
    cut = excerpt.encode("utf-8")[:limit_bytes].decode("utf-8", "ignore")
    return {**base, "excerpt": cut, "excerpt_kind": kind,
            "excerpt_bytes": len(cut.encode("utf-8")), "truncated": True}


def attach_report(item, text, dry):
    """wake ペイロードへ要点抜粋 (3KB 上限) と全文ファイルパスを付ける。

    全文は長さによらず report-<tid>-<ordinal>.md へ保存する
    (dry では書き出さない)。last_report キーは従来の消費側互換のため
    残すが、中身は全文でなく抜粋になる (2000-01-01 スライサー化)。
    """
    if text is None:
        return
    sliced = slice_report(text)
    item["last_report"] = sliced["excerpt"]
    item["excerpt_kind"] = sliced["excerpt_kind"]
    item["report_chars"] = sliced["report_chars"]
    item["report_bytes"] = sliced["report_bytes"]
    item["report_truncated"] = sliced["truncated"]
    ordinal = item.get("ordinal")
    path = os.path.join(
        STATE_DIR,
        f"report-{item['thread_id']}-"
        f"{ordinal if ordinal is not None else 'latest'}.md")
    item["last_report_path"] = path
    if not dry:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)


def fetch_stopvalve(tid):
    """終端 run の停止弁理由（bridges.py t3 runs の stopvalve 同梱）。

    弁が止めた run でなければ None。取得失敗も None（wake 自体は
    止めない。理由が無いことは従来どおりの姿で、握り潰しではない）。
    """
    d = _bridges_json(["t3", "runs", tid], timeout=60)
    sv = d.get("stopvalve") if isinstance(d, dict) else None
    return sv if isinstance(sv, dict) else None


def attach_reports(out, dry):
    """wake 対象へ最終報告を同梱する。

    poll 経由の対象は _report_text に本文が入っている場合がある
    （final_report が単一発言で完結したもの）。それ以外は従来どおり
    messages から末尾群を抽出する。停止弁が止めた run の理由
    （stopvalve）も同梱する：poll 行に既にあればそれを使い、バッチ
    経由で無いものは runs 照会で補う。理由なしの Provider error 143
    だけが wake に載る形を断つため（2000-01-01）。
    """
    need = [item for item in out if "_report_text" not in item]
    fetched = {}
    if need:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            texts = list(pool.map(
                lambda item: fetch_last_report(item["thread_id"]), need))
        fetched = {item["thread_id"]: text
                   for item, text in zip(need, texts)}
    need_sv = [item for item in out if "stopvalve" not in item]
    sv_fetched = {}
    if need_sv:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            svs = list(pool.map(
                lambda item: fetch_stopvalve(item["thread_id"]), need_sv))
        sv_fetched = {item["thread_id"]: sv
                      for item, sv in zip(need_sv, svs)}
    for item in out:
        text = item.pop("_report_text", None)
        if text is None:
            text = fetched.get(item["thread_id"])
        attach_report(item, text, dry)
        sv = sv_fetched.get(item["thread_id"])
        if sv is not None and "stopvalve" not in item:
            item["stopvalve"] = sv


def fastpath_lease(tid):
    """Fast Path (watch_wait.py) の lease が生きていればその dict。

    生存条件 (案A 第1層との協調ルール, 2000-01-01):
    - state == "waiting": /proc/<pid>/cmdline に watch_wait と tid が
      実在し、heartbeat_at が 90 秒以内
    - state == "handed_off": now < grace_until (窓口の ack 待ち猶予窓)
    lease の欠損・破損・失効はいずれも None を返し、due は通常どおり
    wake する (fail-closed)。lease は使い捨てヒントで、正本は台帳。
    """
    path = os.path.join(STATE_DIR, f"fast-wait-{tid}.json")
    try:
        with open(path, encoding="utf-8") as fh:
            lease = json.load(fh)
    except Exception:
        return None
    if not isinstance(lease, dict):
        return None
    now = datetime.now(timezone.utc)
    state = lease.get("state")
    if state == "waiting":
        pid = lease.get("pid")
        hb = parse_iso(lease.get("heartbeat_at") or "")
        if not isinstance(pid, int) or hb is None:
            return None
        if (now - hb).total_seconds() > 90:
            return None
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                cmd = fh.read().decode("utf-8", "ignore")
        except Exception:
            return None
        if "watch_wait" not in cmd or tid not in cmd:
            return None
        return lease
    if state == "handed_off":
        gu = parse_iso(lease.get("grace_until") or "")
        if gu is not None and now < gu:
            return lease
    return None


def load():
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER))
    return {"entries": []}


def save(d):
    os.makedirs(STATE_DIR, exist_ok=True)
    # プロセス固有 tmp: 共有 tmp だと並行実行時に置き換え競合で
    # FileNotFoundError になる（2000-01-01 の flock 化とセット）。
    tmp = f"{LEDGER}.tmp.{os.getpid()}"
    try:
        with open(tmp, "w") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, LEDGER)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@contextlib.contextmanager
def ledger_lock():
    """台帳の read-modify-write を直列化する排他ロック。"""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOCK_PATH, "a+") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_iso(s):
    if s is None:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def cmd_register(tid, label, cohort=None, expected_n=None,
                 origin="main", delivery_mode="user_waiting", run_key=None):
    with ledger_lock():
        d = load()
        entry = next((e for e in d["entries"] if e["thread_id"] == tid), None)
        # 冪等: 同じ派遣の再登録（bridges.py の自動登録と手動登録の重なり、
        # 再実行）が ack 済み・wake 済みの状態を巻き戻すと、同じ完了が
        # もう一度 wake される。掃除より前に判定し、何も触れずに返す。
        if (run_key is not None and entry is not None
                and run_key in (entry.get("run_keys") or [])):
            print(f"already registered {tid} (run-key {run_key})")
            return 0
        # 事故対策（2000-01-01）: 再登録時に前 run の ack ファイルと状態ファイルが
        # 残っていると、監視スクリプトが冒頭の ack チェックで「引退」と誤判定し、
        # 新しい run の完了が永久に届かなくなる（2000-01-01 の実害）。従来は
        # 手順として手で消していたが、register 自身が機械的に掃除する形に変えた。
        removed = []
        for stale in (os.path.join(STATE_DIR, f"ack-{tid}"),
                      os.path.join(STATE_DIR, f"watch-{tid}.json")):
            if os.path.exists(stale):
                os.remove(stale)
                removed.append(os.path.basename(stale))
        if entry is None:
            entry = {"thread_id": tid, "label": label,
                     "registered_at": now(), "acked_at": None,
                     "origin": origin, "delivery_mode": delivery_mode}
            if cohort is not None:
                entry["cohort_id"] = cohort
                if expected_n is not None:
                    entry["expected_n"] = expected_n
            d["entries"].append(entry)
        else:
            # 前 run で ack 済みの台帳が残っていると is-acked が誤判定するため、
            # 再登録では ack 状態もリセットする。ディスパッチャの再 wake 状態も
            # 前 run のものなので合わせて消す。
            entry["label"] = label
            entry["registered_at"] = now()
            entry["acked_at"] = None
            entry["origin"] = origin
            entry["delivery_mode"] = delivery_mode
            # cohort は明示されたときだけ差し替える。再登録のたびに消すと、
            # 束の途中で1本だけ登録し直したときに合流の残件数が壊れる。
            if cohort is not None:
                entry["cohort_id"] = cohort
                if expected_n is not None:
                    entry["expected_n"] = expected_n
            for key in ("acked_ordinal", "acked_run_count", "ack_trigger",
                        "dispatcher_ordinal", "dispatcher_first_complete_at",
                        "dispatcher_last_wake_at", "dispatcher_given_up",
                        "continued_excluded_at", "continued_excluded_reason",
                        "ghost", "ghost_detected_at"):
                entry.pop(key, None)
        if run_key is not None:
            keys = [k for k in (entry.get("run_keys") or []) if k != run_key]
            entry["run_keys"] = (keys + [run_key])[-RUN_KEYS_KEEP:]
        save(d)
    note = f" (removed stale: {', '.join(removed)})" if removed else ""
    print(f"registered {tid}{note}")
    return 0


def cmd_ack(tid, ordinal=None, run_count=None, trigger="proactive_check",
            force=False):
    # 検証ゲート（2000-01-01追加、第4弾手当て）: ack は「既読フラグ」でなく、
    # 最新 run が終端であることの確認を通って初めて記録する。稼働中の run を
    # 誤って ack すると完了報告が永久に届かなくなるため、状態を確認できない
    # 場合も安全側に倒して拒否する（--force が非常口）。
    # latest_run はネットワーク呼び出しなのでロックの外で先に取る。
    # ordinal／run-count が渡されていても状態確認の照会は行う（第1手の
    # 「照会を省く」最適化より誤 ack 防止を優先）。渡された値は記録値として
    # 優先し、照会値はゲート判定と記録値の補完に使う。
    q_ordinal, q_run_count, status = latest_run(tid)
    if not force and status not in TERMINAL:
        if status is None:
            reason = "最新 run の状態を確認できない"
        else:
            reason = f"最新 run の状態が {status} で終端ではない"
        print(f"ack refused {tid}: {reason}（強制する場合は --force）",
              file=sys.stderr)
        return 1
    if ordinal is None:
        ordinal = q_ordinal
    if run_count is None:
        run_count = q_run_count
    with ledger_lock():
        d = load()
        for e in d["entries"]:
            if e["thread_id"] == tid:
                e["acked_at"] = now()
                e["ack_trigger"] = trigger
                # 新しい ack は sweep の continued 照合対象に戻す。
                e.pop("continued_excluded_at", None)
                e.pop("continued_excluded_reason", None)
                if ordinal is not None:
                    # 再 ack で前進するのが本来の使い方（継続 run の処理）。
                    # 古いペイロードの ack が遅れて届いても後退させないよう
                    # 単調に保つ（第3手）。
                    prev = e.get("acked_ordinal")
                    if prev is None or ordinal >= prev:
                        e["acked_ordinal"] = ordinal
                        if run_count is not None:
                            e["acked_run_count"] = run_count
        save(d)
        open(os.path.join(STATE_DIR, f"ack-{tid}"), "w").write(now())
    print(f"acked {tid} (ordinal {ordinal})")
    return 0


def delivery_fields(e):
    """due アイテムへ同梱する届き先情報（案4、第2歩）。

    台帳に値が無い旧エントリは register の既定（origin=main、
    delivery_mode=user_waiting）として出す。wake された側はこの2値で
    配送先と通知の要否を判断する。
    """
    return {"origin": e.get("origin") or "main",
            "delivery_mode": e.get("delivery_mode") or "user_waiting"}


def classify(snapshot, fetched, now_dt, dry):
    """取得済みの状態から wake 対象を組み立てる。

    (out, updates, ghost_detected) を返す。out の要素には最終報告は
    まだ同梱しない（呼び出し側が attach_reports で付ける）。updates は
    thread_id -> (snapshot の registered_at, {field: value}) で、ロック外の
    計算中に再登録されたエントリへ旧 run 向けの状態を書き戻さないための
    照合キー付き。
    """
    out = []
    ghost_detected = []
    updates = {}
    for e in snapshot:
        tid = e["thread_id"]
        ordinal, run_count, status = fetched.get(tid, (None, None, None))
        if e.get("acked_at") or e.get("_ack_file"):
            # ack 済みは、acked_ordinal より新しい終端 run（継続 run）だけが
            # due の対象。acked_ordinal の無い旧形式 ack は、どの run まで
            # 処理済みか読み取り側では判別できないため安全側で対象外の
            # ままにする（第3手）。
            acked_ord = e.get("acked_ordinal")
            if (acked_ord is None or ordinal is None or run_count == 0
                    or ordinal <= acked_ord or status not in TERMINAL):
                continue
        if run_count == 0:
            # run が実在しないスレッドは終端判定のしようがなく、放置すると
            # 毎分の照会が空回りし続ける。登録から30分経っても run が無い
            # ものはゴーストとして照会対象から外し、1回だけ通知する。
            reg = parse_iso(e.get("registered_at"))
            if (reg is not None
                    and (now_dt - reg).total_seconds() >= GHOST_SECS
                    and not dry):
                updates[tid] = (e.get("registered_at"),
                                {"ghost": True,
                                 "ghost_detected_at": now_dt.isoformat()})
                ghost_detected.append(
                    {"thread_id": tid, "label": e["label"],
                     "registered_at": e.get("registered_at")})
            continue
        if status not in TERMINAL:
            continue  # 稼働中、または取得失敗（判定不能は wake しない）
        upd = {}
        if e.get("dispatcher_ordinal") != ordinal:
            # 新しい run の完了。検知状態をリセットする。
            upd = {"dispatcher_ordinal": ordinal,
                   "dispatcher_first_complete_at": now_dt.isoformat(),
                   "dispatcher_last_wake_at": None,
                   "dispatcher_given_up": False}
            first = now_dt
            last = None
            given_up = False
        else:
            first = parse_iso(e.get("dispatcher_first_complete_at")) or now_dt
            if e.get("dispatcher_first_complete_at") is None:
                upd["dispatcher_first_complete_at"] = first.isoformat()
            last = parse_iso(e.get("dispatcher_last_wake_at"))
            given_up = bool(e.get("dispatcher_given_up"))
        if given_up:
            if upd:
                updates[tid] = (e.get("registered_at"), upd)
            continue
        overdue_secs = (now_dt - first).total_seconds()
        if overdue_secs > GIVE_UP_SECS:
            upd["dispatcher_given_up"] = True
            updates[tid] = (e.get("registered_at"), upd)
            out.append({"thread_id": tid, "label": e["label"],
                        "status": status, "ordinal": ordinal, "final": True,
                        **delivery_fields(e)})
            continue
        if last is None or (now_dt - last).total_seconds() >= REWAKE_SECS:
            if not dry:
                upd["dispatcher_last_wake_at"] = now_dt.isoformat()
            out.append({"thread_id": tid, "label": e["label"],
                        "status": status, "ordinal": ordinal,
                        **delivery_fields(e)})
        if upd:
            updates[tid] = (e.get("registered_at"), upd)
    return out, updates, ghost_detected


def apply_updates(updates, dry):
    if not updates or dry:
        return
    with ledger_lock():
        d = load()
        for e in d["entries"]:
            item = updates.get(e["thread_id"])
            if item is None:
                continue
            snap_registered_at, upd = item
            if not upd or e.get("registered_at") != snap_registered_at:
                continue
            if e.get("acked_at"):
                # ack 済みへ書き戻せるのは、ack 済み ordinal より新しい
                # run（継続 run）のディスパッチャ状態だけ。再 wake 時刻
                # だけの更新（dispatcher_ordinal を含まない）は、台帳側の
                # dispatcher_ordinal が対象 ordinal を示す場合に限る。
                # 照合の途中で窓口が同じ run を ack した場合も、対象
                # ordinal <= acked_ordinal になるため書き戻しは止まる。
                eff_ord = upd.get("dispatcher_ordinal",
                                  e.get("dispatcher_ordinal"))
                acked_ord = e.get("acked_ordinal")
                if (eff_ord is None or acked_ord is None
                        or eff_ord <= acked_ord):
                    continue
            e.update(upd)
        save(d)


def _read_jsonl(path):
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if isinstance(rec, dict):
                    rows.append(rec)
    except Exception:
        pass
    return rows


def _parse_iso_opt(s):
    """空・不正な ISO 文字列は None（催促判定の材料読み用）。"""
    if not isinstance(s, str) or not s:
        return None
    try:
        return parse_iso(s)
    except Exception:
        return None


def waiter_nudges(entries, fetched, now_dt, dry):
    """waiter_cmd 発行済みなのに前景 waiter 未起動の便への催促一覧。

    entries は台帳スナップショット（lease 除外前）、fetched は
    tid -> (ordinal, run_count, status)。判定材料は発行ログ
    （fastpath-issued.jsonl、スレッドごとの最新発行だけ見る）、
    lease、配送記録。読めない材料は「起動した証拠なし」として扱うが、
    発行ログに完成コマンドが無い旧記録は催促文面を作れないため対象外
    （推測でコマンドを組み立てない）。終端済みの便は第2層が配送する
    ので催促しない。催促の実施記録は fastpath-nudges.json に残し、
    dry-run では記録も回数消費もしない。
    """
    issued = {}
    for rec in _read_jsonl(os.path.join(STATE_DIR,
                                        "fastpath-issued.jsonl")):
        if rec.get("thread_id"):
            issued[rec["thread_id"]] = rec  # 最新の派遣に対応
    if not issued:
        return []
    by_tid = {e["thread_id"]: e for e in entries}
    deliveries = _read_jsonl(os.path.join(STATE_DIR,
                                          "fastpath-deliveries.jsonl"))
    nudge_path = os.path.join(STATE_DIR, "fastpath-nudges.json")
    try:
        with open(nudge_path, encoding="utf-8") as fh:
            nudged = json.load(fh)
        if not isinstance(nudged, dict):
            nudged = {}
    except Exception:
        nudged = {}
    out = []
    changed = False
    for tid, rec in issued.items():
        if not rec.get("required") or not rec.get("waiter_cmd_issued"):
            continue
        cmd = rec.get("waiter_cmd")
        origin = rec.get("origin")
        if not cmd or not origin:
            continue  # 旧形式・origin 欠落は催促先／文面が作れない
        issued_at = _parse_iso_opt(rec.get("ts"))
        if issued_at is None:
            continue
        if issued_at.tzinfo is None:
            issued_at = issued_at.replace(tzinfo=timezone.utc)
        age = (now_dt - issued_at).total_seconds()
        if age < NUDGE_AFTER_SECS or age > NUDGE_MAX_AGE_SECS:
            continue
        entry = by_tid.get(tid)
        if entry is None or entry.get("ghost"):
            continue
        if (entry.get("delivery_mode") or "user_waiting") != "user_waiting":
            continue
        after_ord = rec.get("after_ordinal")
        acked_ord = entry.get("acked_ordinal")
        if entry.get("acked_at") and (after_ord is None
                                      or (acked_ord is not None
                                          and acked_ord > after_ord)):
            continue  # この派遣は処理済み
        ordinal, _rc, status = fetched.get(tid, (None, None, None))
        if status in TERMINAL and (after_ord is None or ordinal is None
                                   or ordinal > after_ord):
            continue  # 終端済みは第2層が配送する。催促は無意味
        # 前景 waiter が起動した証拠: 発行後に始まった非 detached lease、
        # または発行後の配送記録（skipped／failed 等も「起動した」証拠）。
        started = False
        try:
            with open(os.path.join(STATE_DIR, f"fast-wait-{tid}.json"),
                      encoding="utf-8") as fh:
                lease = json.load(fh)
        except Exception:
            lease = None
        if isinstance(lease, dict) and not lease.get("detached"):
            lease_started = _parse_iso_opt(lease.get("started_at"))
            if lease_started is not None:
                if lease_started.tzinfo is None:
                    lease_started = lease_started.replace(
                        tzinfo=timezone.utc)
                if (lease_started - issued_at).total_seconds() >= -60:
                    started = True
        if not started:
            for d in deliveries:
                if d.get("thread_id") != tid:
                    continue
                dts = _parse_iso_opt(d.get("ts"))
                if dts is None:
                    continue
                if dts.tzinfo is None:
                    dts = dts.replace(tzinfo=timezone.utc)
                if (dts - issued_at).total_seconds() >= -60:
                    started = True
                    break
        if started:
            continue
        key = f"{tid}@{rec.get('ts')}"
        prev = nudged.get(key) or {}
        count = prev.get("count") or 0
        if count >= NUDGE_MAX:
            continue
        last = _parse_iso_opt(prev.get("last_at"))
        if last is not None:
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if (now_dt - last).total_seconds() < NUDGE_REPEAT_SECS:
                continue
        out.append({"thread_id": tid,
                    "label": rec.get("label") or entry.get("label"),
                    "origin": origin,
                    "waiter_cmd": cmd,
                    "verify_cmd": rec.get("verify_cmd"),
                    "issued_at": rec.get("ts"),
                    "age_secs": round(age),
                    "nudge_attempt": count + 1})
        if not dry:
            nudged[key] = {"count": count + 1,
                           "last_at": now_dt.isoformat()}
            changed = True
    if changed:
        # 古い催促記録は掃除する（発行から7日超は二度と対象にならない）。
        cutoff = now_dt.timestamp() - 7 * 86400
        for key in list(nudged):
            last = _parse_iso_opt((nudged[key] or {}).get("last_at"))
            if last is None or last.timestamp() < cutoff:
                del nudged[key]
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            tmp = f"{nudge_path}.tmp.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(nudged, fh, ensure_ascii=False)
            os.replace(tmp, nudge_path)
        except Exception:
            pass  # 記録失敗で due 本体を止めない（次回また催促し得る）
    return out


def cmd_due(dry, wait_secs=0):
    """未 ack エントリと ack 済みの継続 run を一括確認し、wake 対象を出す。

    判定は従来の個別監視フック（TEMPLATE-watch-ack.sh）と同じ形:
    終端状態を検知したら wake、ack まで10分間隔で再 wake、検知から
    6時間を過ぎたら final を1回出して引退（台帳に given_up を記録。
    未 ack のまま残る分は pipeline-watch-sweep が保険として拾う）。
    継続 run で ordinal が進んだら検知状態をリセットして改めて wake する。
    ack 済みエントリも、acked_ordinal より新しい終端 run（継続 run）は
    due に入れる（第3手。以前は sweep の continued が拾うまで遅れた）。
    ただし ack 済みで acked_ordinal が無い旧形式エントリと、
    continued_excluded 付きエントリ（sweep が継続見込みなしと印を
    付けたもの）は照会対象から外す。ack ファイルの存在はスナップ
    ショット写しへ _ack_file として注記し、acked_at と同じ ack 済み
    シグナルとして扱う。

    各アイテムには届き先情報（origin／delivery_mode、台帳に無い旧
    エントリは既定値）を同梱する（案4、第2歩）。配送の判断は wake
    された側が行う。

    waiter_cmd 発行済みなのに前景 waiter が未起動の便は waiter_nudges
    として別枠で出す（2000-01-01、起動忘れ催促。判定は waiter_nudges）。

    wait_secs > 0 のロングポールモードでは、バッチ時点で未終端だった
    もののうち、現 ordinal についてまだ wake していないものだけを
    poll で待つ。終端 run は known_ordinal が一致しても即時に changed
    として返る仕様のため、現 ordinal を wake 済みのものを poll に
    入れると即時応答の繰り返しで wake が連打される。wake 済みのもの
    は従来どおりバッチ照会＋再 wake 規則（600秒）の対象に留める。
    """
    with ledger_lock():
        raw_entries = load()["entries"]
        # コホート（並走の束）の合流状況。ゴースト等の照会除外分も束の
        # 員数には含めるため、フィルタ前の全エントリから数える。
        cohort_summary = {}
        for e in raw_entries:
            cid = e.get("cohort_id")
            if not cid:
                continue
            c = cohort_summary.setdefault(
                cid, {"total": 0, "acked": 0,
                      "expected_n": e.get("expected_n")})
            c["total"] += 1
            if e.get("acked_at"):
                c["acked"] += 1
        for c in cohort_summary.values():
            c["remaining"] = c["total"] - c["acked"]
        snapshot = []
        for e in raw_entries:
            if e.get("ghost"):
                continue
            if e.get("acked_at") and e.get("continued_excluded_at"):
                continue
            entry = dict(e)
            if os.path.exists(os.path.join(STATE_DIR,
                                           f"ack-{e['thread_id']}")):
                entry["_ack_file"] = True
            snapshot.append(entry)
    now_dt = datetime.now(timezone.utc)
    # UUID 形式でない ID はバッチ／ポールに送れない（全体が 400 になる）
    # ため照会対象から外し、個別照会でも処理しない。出所不明の形式が
    # 台帳に混ざっている事実自体は skipped_non_uuid で見えるようにする。
    uuid_entries = [e for e in snapshot if UUID_RE.match(e["thread_id"])]
    skipped = [e["thread_id"] for e in snapshot
               if not UUID_RE.match(e["thread_id"])]
    # Fast Path の lease が生きているスレッドは due から外す (案A の
    # 協調)。バッチ照会と poll 送信リストの両方から外れるため、この
    # フィルタ一箇所で足りる。lease が失効すれば次回から通常 wake。
    all_uuid_entries = list(uuid_entries)
    fastpath_excluded = []
    kept_entries = []
    for e in uuid_entries:
        if fastpath_lease(e["thread_id"]):
            fastpath_excluded.append(e["thread_id"])
        else:
            kept_entries.append(e)
    uuid_entries = kept_entries
    fetched, fallback = fetch_all_runs([e["thread_id"] for e in uuid_entries])
    out, updates, ghost_detected = classify(uuid_entries, fetched, now_dt, dry)
    poll_fallback = False
    if wait_secs > 0 and uuid_entries:
        decided = {item["thread_id"] for item in out}
        ghosted = {g["thread_id"] for g in ghost_detected}
        pending = []
        for e in uuid_entries:
            tid = e["thread_id"]
            if tid in decided or tid in ghosted:
                continue
            _ordinal, _rc, status = fetched.get(tid, (None, None, None))
            if status in TERMINAL:
                continue  # バッチ時点で終端のものは classify が処理済み
            known = _ordinal if _ordinal is not None \
                else (e.get("dispatcher_ordinal") or 0)
            if e.get("acked_at") or e.get("_ack_file"):
                # ack 済みは、acked_ordinal より新しい run（継続 run）が
                # 稼働中のときだけ poll で待つ。処理済み ordinal の run は
                # 待つ意味がない。
                acked_ord = e.get("acked_ordinal")
                if acked_ord is None or known <= acked_ord:
                    continue
            if (e.get("dispatcher_ordinal") == known
                    and (e.get("dispatcher_last_wake_at")
                         or e.get("dispatcher_given_up"))):
                # 現 ordinal は wake 済み。poll に入れると終端 run の
                # 即時応答で wake が連打されるため、再 wake 規則（600秒、
                # バッチ側）に留める。wake 記録は ordinal 単位で見る:
                # 前 ordinal の wake 時刻は新しい run の未 wake 判定に
                # 使わない（第3手）。
                continue
            pending.append((e, known))
        if pending:
            resp = fetch_poll([(e["thread_id"], k) for e, k in pending],
                              wait_secs)
            if resp is None:
                # poll が使えなくてもバッチ時点の状態で判定は済んでいる。
                # 監視を止めず、倒した事実だけを出力に残す。
                poll_fallback = True
            else:
                by_tid = {e["thread_id"]: e for e, _k in pending}
                for row in resp.get("changed") or []:
                    e = by_tid.get(row.get("thread_id"))
                    if e is None:
                        continue
                    latest = row.get("latest") or {}
                    if latest.get("status") not in TERMINAL:
                        continue  # ordinal が進んだだけの変化は wake しない
                    ordinal = latest.get("ordinal")
                    upd = {"dispatcher_ordinal": ordinal,
                           "dispatcher_first_complete_at": now_dt.isoformat(),
                           "dispatcher_given_up": False}
                    if not dry:
                        upd["dispatcher_last_wake_at"] = now_dt.isoformat()
                    updates[e["thread_id"]] = (e.get("registered_at"), upd)
                    item = {"thread_id": e["thread_id"], "label": e["label"],
                            "status": latest.get("status"),
                            "ordinal": ordinal,
                            **delivery_fields(e)}
                    fr = row.get("final_report")
                    if (fr and fr.get("assistant_count") == 1
                            and fr.get("text")):
                        # 単一発言で完結した報告は poll 応答の本文で足りる。
                        # 分割された報告（assistant_count > 1）は末尾だけに
                        # なるため、従来の messages 抽出で全文を取る。
                        item["_report_text"] = fr["text"]
                    if isinstance(row.get("stopvalve"), dict):
                        item["stopvalve"] = row["stopvalve"]
                    out.append(item)
    # pipeline_internal（配管用スレッド。例：<provider-a> 配管用スレッド）は
    # 完了しても wake せず、その場で ack して静かに閉じる（2000-01-01
    # 本人指示：アンカーの回答は報告不要）。失敗・中断・取消は異常検知
    # のため従来どおり wake 対象に残す。
    internal_acked = []
    if out:
        reg_at = {e["thread_id"]: e.get("registered_at")
                  for e in uuid_entries}
        relay = []
        for item in out:
            if (item.get("delivery_mode") == "pipeline_internal"
                    and item.get("status") == "completed"):
                tid = item["thread_id"]
                internal_acked.append(tid)
                if not dry:
                    ack_upd = {"acked_at": now(),
                               "ack_trigger": "pipeline_internal",
                               "acked_ordinal": item.get("ordinal")}
                    if tid in updates:
                        updates[tid][1].update(ack_upd)
                    else:
                        updates[tid] = (reg_at.get(tid), ack_upd)
                    try:
                        open(os.path.join(STATE_DIR, f"ack-{tid}"),
                             "w").write(now())
                    except Exception:
                        pass
            else:
                relay.append(item)
        out = relay
    apply_updates(updates, dry)
    if out:
        # wake された側が messages を取り直す往復と、最終報告の数倍の
        # 文脈読み込みを消すため、終端した報告原文をここで同梱する。
        attach_reports(out, dry)
    nudges = waiter_nudges(all_uuid_entries, fetched, now_dt, dry)
    result = {"due": out}
    if nudges:
        result["waiter_nudges"] = nudges
    if internal_acked:
        result["pipeline_internal_acked"] = internal_acked
    if cohort_summary:
        result["cohorts"] = cohort_summary
    if ghost_detected:
        result["ghost_detected"] = ghost_detected
    if skipped:
        result["skipped_non_uuid"] = skipped
    if fastpath_excluded:
        result["fastpath_excluded"] = fastpath_excluded
    if fallback:
        result["query_fallback"] = "individual"
    if poll_fallback:
        result["poll_fallback"] = "batch_snapshot"
    print(json.dumps(result, ensure_ascii=False))
    return 0


USAGE = ("usage: watch_ack.py register <thread_id> <label> "
         "[--cohort <cid>] [--expected-n <N>] [--origin <id>] "
         "[--delivery-mode <mode>] [--run-key <key>] | "
         "ack <thread_id> [--ordinal N --run-count M] [--trigger <t>] "
         "[--force] | "
         "is-acked <thread_id> | list | check <thread_id> | "
         "due [--dry-run] [--wait N]")


def parse_opts(args, value_flags, bool_flags=()):
    """任意引数を {flag: value} にする。不明な引数や値不足は None。"""
    opts = {}
    i = 0
    while i < len(args):
        a = args[i]
        if a in bool_flags:
            opts[a] = True
            i += 1
        elif a in value_flags:
            if i + 1 >= len(args):
                return None
            opts[a] = args[i + 1]
            i += 2
        else:
            return None
    return opts


def _int_opt(opts, flag):
    """opts の値を int 化する。(value, ok) を返し、未指定は (None, True)。"""
    if flag not in opts:
        return None, True
    try:
        return int(opts[flag]), True
    except ValueError:
        return None, False


def main():
    if len(sys.argv) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "register":
        if len(sys.argv) < 4:
            print(USAGE, file=sys.stderr)
            return 2
        opts = parse_opts(sys.argv[4:], ("--cohort", "--expected-n",
                                         "--origin", "--delivery-mode",
                                         "--run-key"))
        expected_n, ok = _int_opt(opts or {}, "--expected-n")
        if (opts is None or not ok
                or (expected_n is not None and expected_n < 1)
                or opts.get("--delivery-mode", "user_waiting")
                not in DELIVERY_MODES):
            print(USAGE, file=sys.stderr)
            return 2
        return cmd_register(sys.argv[2], sys.argv[3],
                            cohort=opts.get("--cohort"),
                            expected_n=expected_n,
                            origin=opts.get("--origin", "main"),
                            delivery_mode=opts.get("--delivery-mode",
                                                   "user_waiting"),
                            run_key=opts.get("--run-key"))
    if cmd == "ack":
        if len(sys.argv) < 3:
            print(USAGE, file=sys.stderr)
            return 2
        opts = parse_opts(sys.argv[3:], ("--ordinal", "--run-count",
                                         "--trigger"),
                          ("--force",))
        ordinal, ok1 = _int_opt(opts or {}, "--ordinal")
        run_count, ok2 = _int_opt(opts or {}, "--run-count")
        trigger = (opts or {}).get("--trigger", "proactive_check")
        if opts is None or not ok1 or not ok2 or trigger not in TRIGGERS:
            print(USAGE, file=sys.stderr)
            return 2
        return cmd_ack(sys.argv[2], ordinal, run_count, trigger,
                       "--force" in opts)
    if cmd == "due":
        args = sys.argv[2:]
        wait_secs = 0
        if "--wait" in args:
            i = args.index("--wait")
            if i + 1 >= len(args):
                print(USAGE, file=sys.stderr)
                return 2
            try:
                wait_secs = int(args[i + 1])
            except ValueError:
                print(USAGE, file=sys.stderr)
                return 2
        return cmd_due("--dry-run" in args, wait_secs)
    d = load()
    if cmd == "check":
        tid = sys.argv[2]
        problems = []
        entry = next((e for e in d["entries"] if e["thread_id"] == tid), None)
        if entry is None:
            problems.append("台帳に登録がない（register が必要）")
        elif entry["acked_at"]:
            problems.append("台帳が ack 済みのまま（再登録でリセットが必要）")
        else:
            print(f"台帳: 登録済み・未 ack（{entry['label']}）")
        ack_path = os.path.join(STATE_DIR, f"ack-{tid}")
        if os.path.exists(ack_path):
            problems.append("ack ファイルが残っている（次回ポーリングで retiring になる）")
        else:
            print("ack ファイル: なし")
        defs_dir = os.path.expanduser("~/hooks/definitions")
        found = []
        if os.path.isdir(defs_dir):
            for name in sorted(os.listdir(defs_dir)):
                if not name.endswith(".json"):
                    continue
                try:
                    raw = open(os.path.join(defs_dir, name)).read()
                except Exception:
                    continue
                if tid in raw:
                    try:
                        dj = json.loads(raw)
                    except Exception:
                        dj = {}
                    found.append((name, dj.get("enabled")))
        # 単一ディスパッチャ（t3-watch-dispatcher）が台帳の未 ack
        # エントリを一括で見るため、個別フックが無い／disabled でも
        # ディスパッチャが enabled なら監視は有効。
        disp_path = os.path.join(defs_dir, "t3-watch-dispatcher.json")
        disp_enabled = False
        if os.path.exists(disp_path):
            try:
                disp_enabled = bool(json.load(open(disp_path)).get("enabled"))
            except Exception:
                disp_enabled = False
        if any(en for _, en in found):
            names = ", ".join(n for n, en in found if en)
            print(f"フック定義: enabled（{names}）")
        elif disp_enabled:
            print("フック定義: 個別フックなし／disabled"
                  "（t3-watch-dispatcher が台帳を一括監視）")
        elif not found:
            problems.append("このスレッドを監視するフック定義が見つからず、"
                            "t3-watch-dispatcher も無いか disabled")
        else:
            problems.append("フック定義はあるが全て disabled で、"
                            "t3-watch-dispatcher も無いか disabled"
                            "（hooks.enable が必要）")
        ordinal, _rc, status = latest_run(tid)
        if ordinal is not None:
            print(f"最新 run: #{ordinal} {status}")
        for p in problems:
            print(f"NG: {p}")
        if problems:
            return 1
        print("check OK: 監視は有効（retiring の原因なし）")
    elif cmd == "is-acked":
        tid = sys.argv[2]
        acked = os.path.exists(os.path.join(STATE_DIR, f"ack-{tid}")) or \
            any(e["thread_id"] == tid and e["acked_at"] for e in d["entries"])
        return 0 if acked else 1
    elif cmd == "list":
        for e in d["entries"]:
            print(("ACKED " if e["acked_at"] else "OPEN  "),
                  e["thread_id"], e["label"])
    else:
        print("unknown command", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
