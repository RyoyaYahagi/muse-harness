#!/usr/bin/env python3
"""backup_freshness_check.py — 日次バックアップの失敗検知（一般化版）。

背景の型: バックアップが連続失敗していたのに、別の作業で偶然
見つけるまで誰も気づかない。送信側に通知が無い構成では、受信側
または第三の場所で日次に「最新スナップショットが閾値時間以内か」
を実物で確認し、古ければ報告させる。宛先不達・送信側停止・
スクリプト故障・stage 作成失敗をまとめて拾う。

exit code:
  0 = 正常（最新スナップショットが閾値以内、stage/timer/service
      異常なし）
  2 = 異常検知（報告対象）
  1 = 判定自体の失敗（SSH 不達など。fail-open で報告対象）
結果は状態ファイルにも書く。パスワード値は読まない・出さない
（送信側でパスワードファイル参照のみ）。

環境固有の値は環境変数で外出しする（コードに実値を書かない）:
- BACKUP_CHECK_SSH: 送信側へ入る SSH ラッパーのパス（必須）。
  引数 `bash -s` を渡して呼び、標準入力のシェルスクリプトを実行する形。
- BACKUP_REMOTE_PATH: 送信側で restic 等を探す PATH の前置分。
- BACKUP_REPOSITORY: restic リポジトリ指定。
- BACKUP_PASSWORD_FILE: 送信側のパスワードファイルのパス。
- BACKUP_SERVICE / BACKUP_TIMER: systemd user ユニット名。
- BACKUP_STAGE_STATUS: stage 状態ファイルのパス（任意）。
- BACKUP_STAGE_KEYS: 正常値 ok を期待する stage キー
  （カンマ区切り。stage 状態ファイルのキー名）。
- BACKUP_CHECK_STATE: 状態ファイルの出力先
  （既定 ~/.local/state/backup-freshness-check.json）。
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path.home()


def _state_path():
    return Path(os.environ.get(
        "BACKUP_CHECK_STATE",
        str(HOME / ".local" / "state"
            / "backup-freshness-check.json")))


def _stage_keys():
    return [k.strip() for k in
            os.environ.get("BACKUP_STAGE_KEYS", "").split(",")
            if k.strip()]


def build_remote_script():
    """送信側で実行する読み取り専用スクリプトを組み立てる。

    実値は環境変数から受け取り、shlex.quote で埋める。値が
    未設定の項目は、その確認自体を飛ばす（判定を止めない）。
    """
    lines = []
    path_prefix = os.environ.get("BACKUP_REMOTE_PATH", "")
    if path_prefix:
        lines.append(
            f"export PATH={shlex.quote(path_prefix)}:$PATH")
    repo = os.environ.get("BACKUP_REPOSITORY", "")
    if repo:
        lines.append(
            f"export RESTIC_REPOSITORY={shlex.quote(repo)}")
    pw_file = os.environ.get("BACKUP_PASSWORD_FILE", "")
    if pw_file:
        lines.append(
            f"export RESTIC_PASSWORD_FILE={shlex.quote(pw_file)}")
    service = os.environ.get("BACKUP_SERVICE", "")
    if service:
        lines.append(
            "systemctl --user show " + shlex.quote(service)
            + " -p Result -p ExecMainStatus"
            " -p ExecMainExitTimestamp -p ActiveState"
            " | sed 's/^/service_/'")
    timer = os.environ.get("BACKUP_TIMER", "")
    if timer:
        lines.append(
            "systemctl --user show " + shlex.quote(timer)
            + " -p ActiveState -p NextElapseUSecRealtime"
            " -p LastTriggerUSec | sed 's/^/timer_/'")
    stage_status = os.environ.get("BACKUP_STAGE_STATUS", "")
    if stage_status:
        quoted = shlex.quote(stage_status)
        lines.append(
            f"if [ -f {quoted} ]; then"
            f" sed 's/^/stage_/' {quoted};"
            " else echo \"stage_missing=1\"; fi")
    lines.append(r"""
restic snapshots --json 2>/tmp/backup-check.err | python3 -c "
import json,sys
try:
    d=json.load(sys.stdin)
except Exception as e:
    print('snapshot_error=parse:'+str(e)); sys.exit(0)
if not d:
    print('snapshot_error=empty'); sys.exit(0)
d.sort(key=lambda x:x['time'])
print('snapshot_count=%d' % len(d))
print('snapshot_id=' + d[-1]['short_id'])
print('snapshot_time=' + d[-1]['time'])
print('snapshot_paths=%d' % len(d[-1].get('paths',[])))
" || echo "snapshot_error=restic_failed"
""")
    return "\n".join(lines)


def parse_remote(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def evaluate(info, now, max_age_hours, stage_keys=None):
    if stage_keys is None:
        stage_keys = _stage_keys()
    alerts = []
    if info.get("timer_ActiveState") not in (None, "active"):
        alerts.append(
            f"timerがactiveでない: {info.get('timer_ActiveState')}")
    result = info.get("service_Result")
    if result not in (None, "success"):
        alerts.append(
            f"service Result={result} "
            f"ExecMainStatus={info.get('service_ExecMainStatus')} "
            f"終了={info.get('service_ExecMainExitTimestamp')}")
    if info.get("stage_missing") == "1" and stage_keys:
        alerts.append("backup-stage状態ファイルが無い")
    for key in stage_keys:
        full = f"stage_{key}"
        if info.get(full) not in (None, "ok"):
            alerts.append(
                f"backup-stage作成失敗: {full}={info.get(full)} "
                f"(staged_at={info.get('stage_staged_at')})")
    if info.get("snapshot_error"):
        alerts.append(
            f"スナップショット確認失敗: {info['snapshot_error']}"
            "（宛先不達の可能性）")
        return alerts
    stamp = info.get("snapshot_time")
    if not stamp:
        alerts.append("最新スナップショット時刻が取れない")
        return alerts
    try:
        last = datetime.fromisoformat(stamp)
    except ValueError:
        alerts.append(f"スナップショット時刻が解釈できない: {stamp}")
        return alerts
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    age_h = (now - last).total_seconds() / 3600
    info["snapshot_age_hours"] = round(age_h, 1)
    if age_h > max_age_hours:
        alerts.append(
            f"最新スナップショットが{age_h:.1f}時間前"
            f"（閾値{max_age_hours}時間）: "
            f"{info.get('snapshot_id')} {stamp}")
    return alerts


def _write_state(out):
    state = _state_path()
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age-hours", type=float, default=26.0)
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    out = {"checked_at": now.isoformat(timespec="seconds"),
           "max_age_hours": args.max_age_hours}
    ssh = os.environ.get("BACKUP_CHECK_SSH", "")
    if not ssh:
        out["alerts"] = ["判定失敗: BACKUP_CHECK_SSH が未設定"]
        out["status"] = "check_failed"
        _write_state(out)
        return 1
    try:
        proc = subprocess.run([ssh, "bash -s"],
                              input=build_remote_script(),
                              capture_output=True, text=True,
                              timeout=90)
    except (subprocess.TimeoutExpired, OSError) as e:
        out["alerts"] = [f"判定失敗: 送信側へSSHできない ({e})"]
        out["status"] = "check_failed"
        _write_state(out)
        return 1
    if proc.returncode != 0 and "snapshot_" not in proc.stdout:
        out["alerts"] = [
            f"判定失敗: ssh exit={proc.returncode} "
            f"stderr={proc.stderr.strip()[-300:]}"]
        out["status"] = "check_failed"
        _write_state(out)
        return 1
    info = parse_remote(proc.stdout)
    alerts = evaluate(info, now, args.max_age_hours)
    out["info"] = info
    out["alerts"] = alerts
    out["status"] = "alert" if alerts else "ok"
    _write_state(out)
    return 2 if alerts else 0


if __name__ == "__main__":
    sys.exit(main())
