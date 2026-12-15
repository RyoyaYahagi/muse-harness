#!/usr/bin/env python3
"""outing_precheck.py — 外出系定期ジョブの前段スクリプト判定（一般化版）。

対象が無い日にも起動する外出案内系ジョブの前段判定。カレンダーを
スクリプトで読み、「対象候補が確実に無い」日だけ skip を返す。
判定が微妙な予定は必ず wake 側に倒す（案内漏れの損 > 空振りの損）。

使い方:
  outing_precheck.py --job departure-morning   # 今日
  outing_precheck.py --job departure-eve       # 明日
  outing_precheck.py --job belongings-register # 今後7日
終了コード: 0=wake（通常手順へ）/ 4=skip（対象なし、無音終了可）/
1=判定失敗（fail-open: 呼び出し側は通常手順へ進むこと）。
stdout は判定 JSON 1行（verdict / candidates / checked）。

対象の物差しは各ジョブ本体の対象判定と同一に保つ:
- outing: 現地に行く外出だけ。オンラインのみ・場所なし終日・
  定例予定は対象外。場所不明の時刻つき予定は wake（未確認）。
- belongings: 大事な予定（旅行・対面の用件等）の
  キーワードがあるものだけ。日常の外出は対象外。

環境固有の値は環境変数で外出しする:
- CALENDAR_CLI: カレンダー読み取り CLI のパス（必須）。
  `calendar +agenda <window> --timezone <tz> --format json` の形で
  呼べ、{"events": [...]} を返すものを想定する。
- OUTING_TIMEZONE: タイムゾーン名（既定 UTC）。
- OUTING_ROUTINE_TITLES: 定例として除外する予定名（カンマ区切り）。
- OUTING_IMPORTANT_KEYWORDS: belongings 判定の追加キーワード
  （カンマ区切り）。生活側の固有語はここで足し、コードに書かない。
デバイス側のデータをスクリプトから読む口が無いジョブは対象外:
安全な skip 判定が作れないものは前段判定を置かない。
"""
import argparse
import json
import os
import re
import subprocess
import sys

JOBS = {
    "departure-morning": ("outing", ["--today"]),
    "departure-eve": ("outing", ["--tomorrow"]),
    "belongings-register": ("belongings", ["--days", "7"]),
}
_ONLINE_RE = re.compile(
    r"google\s*meet|teams|zoom|オンライン|電話|https?://",
    re.IGNORECASE)
_IMPORTANT_BASE = r"旅行|宿泊|飛行機|対面"


def _important_re():
    extra = [re.escape(k.strip()) for k in
             os.environ.get("OUTING_IMPORTANT_KEYWORDS", "").split(",")
             if k.strip()]
    pattern = _IMPORTANT_BASE
    if extra:
        pattern += "|" + "|".join(extra)
    return re.compile(pattern)


def _routine_titles():
    return {t.strip() for t in
            os.environ.get("OUTING_ROUTINE_TITLES", "").split(",")
            if t.strip()}


def _is_timed(ev):
    if ev.get("all_day"):
        return False
    start = ev.get("start")
    if isinstance(start, dict):
        return bool(start.get("dateTime"))
    return isinstance(start, str) and "T" in start


def _start_str(ev):
    start = ev.get("start")
    if isinstance(start, dict):
        return start.get("dateTime") or start.get("date") or ""
    return start or ""


def classify(events, mode, routine_titles=None, important_re=None):
    """events（agenda 形式）から wake/skip を判定する純関数。"""
    if routine_titles is None:
        routine_titles = _routine_titles()
    if important_re is None:
        important_re = _important_re()
    candidates = []
    for ev in events or []:
        if not isinstance(ev, dict) or not _is_timed(ev):
            continue
        summary = (ev.get("summary") or "").strip()
        location = (ev.get("location") or "").strip()
        if summary in routine_titles:
            continue
        online = bool(_ONLINE_RE.search(location)) or \
            bool(_ONLINE_RE.search(summary))
        if mode == "belongings":
            if online or not important_re.search(
                    summary + " " + location):
                continue
            reason = "important_keyword"
        else:  # outing
            if online and not important_re.search(summary):
                continue
            # 場所が物理的でも不明でも wake。オンライン明記だけが
            # skip 根拠で、それ以外は未確認として後段に渡す。
            reason = "physical_location" if location \
                else "unknown_location"
            if online:
                reason = "important_but_online_marker"
        candidates.append({"summary": summary, "location": location,
                           "start": _start_str(ev), "reason": reason})
    return {"verdict": "wake" if candidates else "skip",
            "mode": mode, "checked": len(events or []),
            "candidates": candidates}


def fetch_events(window_args):
    cli = os.environ.get("CALENDAR_CLI", "")
    if not cli:
        raise RuntimeError("CALENDAR_CLI is not set")
    tz = os.environ.get("OUTING_TIMEZONE", "UTC")
    proc = subprocess.run(
        [cli, "calendar", "+agenda", *window_args,
         "--timezone", tz, "--format", "json"],
        capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(
            f"+agenda failed rc={proc.returncode}: "
            f"{(proc.stderr or proc.stdout)[:300]}")
    data = json.loads(proc.stdout)
    return data.get("events") or []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--job", required=True, choices=sorted(JOBS))
    args = ap.parse_args(argv)
    mode, window = JOBS[args.job]
    try:
        result = classify(fetch_events(window), mode)
    except Exception as e:  # fail-open: 判定失敗で案内を止めない
        print(json.dumps({"verdict": "wake", "job": args.job,
                          "error": f"precheck failed: {e!s:.300}"},
                         ensure_ascii=False))
        return 1
    result["job"] = args.job
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["verdict"] == "wake" else 4


if __name__ == "__main__":
    sys.exit(main())
