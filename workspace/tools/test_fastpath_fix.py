#!/usr/bin/env python3
"""Fast Path 再発防止（2000-01-01）の unittest。標準ライブラリのみ。

対象モジュールの置き場は環境変数 FASTPATH_SRC で切り替える（既定は
このファイルの隣の bridges/）。red-first の確認は、変更前の写し（orig）を
FASTPATH_SRC に指定して実行し、変更後の写しで通ることを示す。

「特性テスト」と書いたものは、変更前でも通ることを意図している（既存の
挙動を壊していないことの固定。red-first の対象外）。
"""
import contextlib
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("FASTPATH_SRC") or os.path.join(HERE, "bridges")
SRC = os.path.abspath(SRC)
sys.path.insert(0, SRC)

import watch_ack as wa  # noqa: E402
import watch_wait as ww  # noqa: E402
import fastpath_stats as fs  # noqa: E402

TID = "00000000-0000-4000-8000-000000000007"
UTC = timezone.utc


def iso(dt):
    return dt.isoformat()


def now():
    return datetime.now(UTC)


class StateDirCase(unittest.TestCase):
    """STATE_DIR を一時ディレクトリへ差し替える共通土台。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state = self._tmp.name
        patches = [
            mock.patch.object(wa, "STATE_DIR", self.state),
            mock.patch.object(wa, "LEDGER",
                              os.path.join(self.state, "watch-ledger.json")),
            mock.patch.object(wa, "LOCK_PATH",
                              os.path.join(self.state,
                                           "watch-ledger.json.lock")),
            mock.patch.object(fs, "STATE_DIR", self.state),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def write_json(self, name, data):
        with open(os.path.join(self.state, name), "w") as fh:
            json.dump(data, fh)

    def read_json(self, name):
        with open(os.path.join(self.state, name)) as fh:
            return json.load(fh)

    def ledger_entry(self, tid=TID):
        d = self.read_json("watch-ledger.json")
        return next(e for e in d["entries"] if e["thread_id"] == tid)


# ---------------------------------------------------------------------------
# 1. watch_ack.py register の冪等化
# ---------------------------------------------------------------------------
class RegisterIdempotency(StateDirCase):

    def register(self, *a, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = wa.cmd_register(*a, **kw)
        self.assertEqual(rc, 0)
        return out.getvalue()

    def test_same_run_key_is_noop_and_keeps_ack_state(self):
        # 二重 register が ack 済み・wake 済みの状態を巻き戻すと、同じ
        # 完了が再 wake される（二重配送）。同じ鍵なら何も触れない。
        self.register(TID, "job", run_key="cr:abc")
        e = self.ledger_entry()
        e.update({"acked_at": "2000-01-01T00:00:00+00:00",
                  "acked_ordinal": 1, "dispatcher_ordinal": 1,
                  "dispatcher_last_wake_at": "2000-01-01T00:00:00+00:00"})
        self.write_json("watch-ledger.json", {"entries": [e]})
        ack_file = os.path.join(self.state, f"ack-{TID}")
        open(ack_file, "w").write("x")

        out = self.register(TID, "job again", run_key="cr:abc")

        after = self.ledger_entry()
        self.assertEqual(after["acked_at"], "2000-01-01T00:00:00+00:00")
        self.assertEqual(after["acked_ordinal"], 1)
        self.assertEqual(after["dispatcher_ordinal"], 1)
        self.assertEqual(after["label"], "job")
        self.assertTrue(os.path.exists(ack_file))
        self.assertIn("already registered", out)
        self.assertEqual(len(self.read_json("watch-ledger.json")["entries"]), 1)

    def test_new_run_key_resets_ack_like_a_continuation(self):
        self.register(TID, "job", run_key="run:t:2")
        e = self.ledger_entry()
        e.update({"acked_at": "2000-01-01T00:00:00+00:00",
                  "acked_ordinal": 2})
        self.write_json("watch-ledger.json", {"entries": [e]})

        self.register(TID, "job", run_key="run:t:3")

        after = self.ledger_entry()
        self.assertIsNone(after["acked_at"])
        self.assertNotIn("acked_ordinal", after)
        self.assertEqual(after["run_keys"], ["run:t:2", "run:t:3"])

    def test_run_keys_are_bounded(self):
        for i in range(30):
            self.register(TID, "job", run_key=f"k{i}")
        keys = self.ledger_entry()["run_keys"]
        self.assertEqual(len(keys), 20)
        self.assertEqual(keys[-1], "k29")

    def test_cli_accepts_run_key(self):
        argv = ["watch_ack.py", "register", TID, "job", "--run-key", "cr:x"]
        with mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()):
            rc = wa.main()
        self.assertEqual(rc, 0)
        self.assertEqual(self.ledger_entry()["run_keys"], ["cr:x"])

    def test_characterization_keyless_register_still_resets_ack(self):
        # 特性テスト: 鍵なしの旧来の手動 register は従来どおり
        # ack 状態をリセットする（継続 run の再登録に必要）。
        self.register(TID, "job")
        e = self.ledger_entry()
        e.update({"acked_at": "2000-01-01T00:00:00+00:00",
                  "acked_ordinal": 1})
        self.write_json("watch-ledger.json", {"entries": [e]})
        self.register(TID, "job")
        self.assertIsNone(self.ledger_entry()["acked_at"])


# ---------------------------------------------------------------------------
# 3a. watch_wait.py: delivered_at と、切り離し起動の安全策
# ---------------------------------------------------------------------------
class FlakyStdout(io.StringIO):
    """flush が失敗する stdout（手渡しの失敗を模す）。"""

    def flush(self):
        raise BrokenPipeError("handoff target gone")


class WatchWaitCase(StateDirCase):

    def terminal_resp(self, ordinal=2, status="completed"):
        return {"changed": [{"thread_id": TID,
                             "latest": {"ordinal": ordinal, "status": status},
                             "final_report": {"assistant_count": 1,
                                              "text": "REPORT-BODY"}}]}

    def run_wait(self, extra=(), resp=None, stdout=None, poll=None):
        # --origin は 2000-01-01 導入の必須ガード（派遣元チャットの明示が
        # Fast Path の必須要件）に対応して渡す。テスト用の値として
        # ガードが受け付ける 'main' を使う。
        argv = ["watch_wait.py", "--thread", TID, "--after-ordinal", "1",
                "--label", "t", "--grace", "90", "--origin", "main", *extra]
        out = stdout if stdout is not None else io.StringIO()
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(wa, "fetch_poll", side_effect=poll,
                                  return_value=resp or self.terminal_resp()), \
                mock.patch.object(wa, "fetch_last_report", return_value=None), \
                mock.patch.object(ww.time, "sleep", lambda s: None), \
                contextlib.redirect_stdout(out):
            rc = ww.main()
        return rc, out

    def lease(self):
        return self.read_json(f"fast-wait-{TID}.json")

    def deliveries(self):
        p = os.path.join(self.state, "fastpath-deliveries.jsonl")
        if not os.path.exists(p):
            return []
        return [json.loads(x) for x in open(p) if x.strip()]


class DeliveredAt(WatchWaitCase):

    def test_handoff_records_delivered_at_after_stdout_succeeds(self):
        rc, out = self.run_wait()
        self.assertEqual(rc, 0)
        lease = self.lease()
        self.assertEqual(lease["state"], "handed_off")
        self.assertIn("delivered_at", lease)
        delivered = datetime.fromisoformat(lease["delivered_at"])
        handed = datetime.fromisoformat(lease["handed_off_at"])
        self.assertGreaterEqual(delivered, handed)
        self.assertIn("FASTPATH_HANDOFF", out.getvalue())

    def test_delivered_at_does_not_change_grace_or_state(self):
        # 第2層の判定材料（state / grace_until）は変えない。
        rc, _ = self.run_wait()
        lease = self.lease()
        self.assertEqual(lease["state"], "handed_off")
        handed = datetime.fromisoformat(lease["handed_off_at"])
        grace = datetime.fromisoformat(lease["grace_until"])
        self.assertEqual(grace - handed, timedelta(seconds=90))
        self.assertEqual(lease["ordinal"], 2)

    def test_no_delivered_at_when_stdout_flush_fails(self):
        rc, _ = self.run_wait(stdout=FlakyStdout())
        lease = self.lease()
        self.assertEqual(lease["state"], "handed_off")
        self.assertNotIn("delivered_at", lease)

    def test_characterization_handoff_lease_and_record(self):
        # 特性テスト: 手渡し時の lease と配送記録の中身は従来どおり。
        rc, out = self.run_wait()
        recs = self.deliveries()
        self.assertEqual([r["result"] for r in recs], ["handed_off"])
        self.assertEqual(recs[0]["ordinal"], 2)
        self.assertIn("REPORT-BODY", out.getvalue())
        self.assertIn("ack command:", out.getvalue())


class DetachedMode(WatchWaitCase):
    """bridges.py が切り離して起動する場合（stdout が派遣元に届かない）。"""

    def test_detached_terminal_never_claims_handoff(self):
        # handed_off（猶予90秒）や delivered_at を立てると、誰にも届いて
        # いない配送を「届いた」と主張し、第2層を90秒止めてしまう。
        rc, out = self.run_wait(extra=["--detached"])
        self.assertEqual(rc, 0)
        lease = self.lease()
        self.assertNotEqual(lease["state"], "handed_off")
        self.assertNotIn("delivered_at", lease)
        self.assertNotIn("grace_until", lease)
        self.assertEqual([r["result"] for r in self.deliveries()],
                         ["detached_terminal"])
        self.assertIsNone(wa.fastpath_lease(TID))  # 第2層は即座に通常 wake

    def test_detached_yields_to_a_foreign_live_lease_at_start(self):
        other = {"pid": os.getpid() + 1, "thread_id": TID, "state": "waiting",
                 "heartbeat_at": iso(now())}
        with mock.patch.object(wa, "fastpath_lease", return_value=other):
            rc, out = self.run_wait(extra=["--detached"],
                                    poll=AssertionError("must not poll"))
        self.assertEqual(rc, 0)
        self.assertIn("FASTPATH_SKIPPED duplicate", out.getvalue())
        self.assertEqual([r["result"] for r in self.deliveries()],
                         ["skipped_duplicate"])

    def test_detached_yields_when_a_foreground_waiter_takes_the_lease(self):
        # 手動の前景 waiter が後から lease を取った場合、切り離し側が
        # 終端時に lease を上書きして handed_off を壊してはならない。
        foreign = {"pid": os.getpid() + 1, "thread_id": TID,
                   "state": "handed_off", "ordinal": 2,
                   "grace_until": iso(now() + timedelta(seconds=60))}
        calls = {"n": 0}

        def poll(pairs, wait):
            calls["n"] += 1
            self.write_json(f"fast-wait-{TID}.json", foreign)
            return self.terminal_resp()

        rc, out = self.run_wait(extra=["--detached"], poll=poll)
        self.assertEqual(rc, 0)
        self.assertEqual(self.lease(), foreign)
        self.assertEqual([r["result"] for r in self.deliveries()], [])
        self.assertIn("FASTPATH_YIELDED", out.getvalue())

    def _fill_leases(self, n, detached):
        for i in range(n):
            tid = f"11111111-1111-4111-8111-{i:012d}"
            self.write_json(f"fast-wait-{tid}.json",
                            {"pid": 1, "thread_id": tid, "state": "waiting",
                             "heartbeat_at": iso(now()),
                             **({"detached": True} if detached else {})})

    def _live_stub(self, tid):
        try:
            return self.read_json(f"fast-wait-{tid}.json")
        except FileNotFoundError:
            return None

    def test_detached_leases_do_not_consume_the_foreground_cap(self):
        self._fill_leases(10, detached=True)
        with mock.patch.object(wa, "fastpath_lease", self._live_stub):
            rc, out = self.run_wait()  # 前景
        self.assertEqual(self.lease()["state"], "handed_off")
        self.assertNotIn("skipped_cap", [r["result"] for r in self.deliveries()])

    def test_detached_waiters_are_capped_among_themselves(self):
        self._fill_leases(10, detached=True)
        with mock.patch.object(wa, "fastpath_lease", self._live_stub):
            rc, out = self.run_wait(extra=["--detached"],
                                    poll=AssertionError("must not poll"))
        self.assertIn("FASTPATH_SKIPPED cap", out.getvalue())

    def test_detached_lease_is_marked(self):
        rc, out = self.run_wait(extra=["--detached"])
        self.assertTrue(self.lease().get("detached"))

    def test_characterization_foreground_cap_still_applies(self):
        # 特性テスト: 前景 waiter 同士の上限（10本）は従来どおり。
        self._fill_leases(10, detached=False)
        with mock.patch.object(wa, "fastpath_lease", self._live_stub):
            rc, out = self.run_wait(poll=AssertionError("must not poll"))
        self.assertIn("FASTPATH_SKIPPED cap", out.getvalue())

    def test_characterization_foreground_start_does_not_yield(self):
        # 特性テスト: --detached なしでは、生きた他 lease があっても
        # 従来どおり自分の lease を書いて待ち受ける。
        other = {"pid": os.getpid() + 1, "thread_id": TID, "state": "waiting",
                 "heartbeat_at": iso(now())}
        with mock.patch.object(wa, "fastpath_lease", return_value=other):
            rc, out = self.run_wait()
        self.assertEqual(self.lease()["state"], "handed_off")


# ---------------------------------------------------------------------------
# 3b. fastpath_stats.py: late_ack の分類
# ---------------------------------------------------------------------------
class StatsCase(StateDirCase):

    def run_stats(self):
        with mock.patch.object(sys, "argv", ["fastpath_stats.py"]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            fs.main()
        return json.loads(out.getvalue())

    def seed(self, delay_secs, lease=None, ordinal=2):
        t0 = now() - timedelta(hours=2)
        self.write_json("watch-ledger.json", {"entries": [{
            "thread_id": TID, "label": "x", "registered_at": iso(t0),
            "acked_at": iso(t0 + timedelta(seconds=delay_secs))}]})
        with open(os.path.join(self.state, "fastpath-deliveries.jsonl"),
                  "w") as fh:
            fh.write(json.dumps({"ts": iso(t0), "thread_id": TID,
                                 "label": "x", "result": "handed_off",
                                 "ordinal": ordinal,
                                 "waited_secs": 5.0}) + "\n")
        if lease is not None:
            self.write_json(f"fast-wait-{TID}.json", lease)
        return t0


class LateAckClassification(StatsCase):

    def handed_off_lease(self, **extra):
        base = {"pid": 1, "thread_id": TID, "state": "handed_off",
                "ordinal": 2, "handed_off_at": iso(now()),
                "grace_until": iso(now())}
        base.update(extra)
        return base

    def test_late_ack_with_delivered_at_is_info_not_anomaly(self):
        self.seed(700, self.handed_off_lease(delivered_at=iso(now())))
        out = self.run_stats()
        self.assertEqual([a for a in out["anomalies"]
                          if a["kind"] == "late_ack"], [])
        info = out["info"]
        self.assertEqual(len(info), 1)
        self.assertEqual(info[0]["kind"], "late_ack_pending_consumption")
        self.assertEqual(info[0]["thread_id"], TID)
        self.assertEqual(info[0]["ack_delay_secs"], 700)

    def test_late_ack_without_delivered_at_stays_anomaly(self):
        self.seed(700, self.handed_off_lease())
        out = self.run_stats()
        kinds = [a["kind"] for a in out["anomalies"]]
        self.assertEqual(kinds, ["late_ack"])
        self.assertEqual(out.get("info", []), [])

    def test_late_ack_without_lease_stays_anomaly(self):
        self.seed(700)
        out = self.run_stats()
        self.assertEqual([a["kind"] for a in out["anomalies"]], ["late_ack"])

    def test_delivered_at_of_another_run_does_not_excuse(self):
        # lease は新しい run で上書きされ得る。別 ordinal の delivered_at
        # では、この配送が届いた証拠にならない（異常側に倒す）。
        self.seed(700, self.handed_off_lease(delivered_at=iso(now()),
                                             ordinal=9))
        out = self.run_stats()
        self.assertEqual([a["kind"] for a in out["anomalies"]], ["late_ack"])

    def test_unparseable_delivered_at_does_not_excuse(self):
        self.seed(700, self.handed_off_lease(delivered_at="garbage"))
        out = self.run_stats()
        self.assertEqual([a["kind"] for a in out["anomalies"]], ["late_ack"])

    def test_characterization_ack_delay_origin_is_handoff_record_ts(self):
        # 特性テスト: ack 遅延の起点は配送記録の ts（watch_wait が終端を
        # 検知して手渡しを記録した時刻）。派遣時刻ではない。
        self.seed(203.2, self.handed_off_lease())
        out = self.run_stats()
        self.assertEqual(out["median_ack_delay_secs"], 203.2)
        self.assertEqual(out["anomalies"], [])

    def test_characterization_short_delay_is_neither(self):
        self.seed(100, self.handed_off_lease(delivered_at=iso(now())))
        out = self.run_stats()
        self.assertEqual(out["anomalies"], [])
        self.assertEqual(out.get("info", []), [])

class AckOrdinalMatching(StatsCase):
    """2000-01-01: 過去 ordinal 配送 vs 最新 acked_at の偽 late_ack 対策。"""

    def seed_acked_ordinal(self, rec_ordinal, acked_ordinal, delay=5000):
        t0 = now() - timedelta(hours=3)
        self.write_json("watch-ledger.json", {"entries": [{
            "thread_id": TID, "label": "x", "registered_at": iso(t0),
            "acked_at": iso(t0 + timedelta(seconds=delay)),
            "acked_ordinal": acked_ordinal}]})
        with open(os.path.join(self.state, "fastpath-deliveries.jsonl"),
                  "w") as fh:
            fh.write(json.dumps({"ts": iso(t0), "thread_id": TID,
                                 "label": "x", "result": "handed_off",
                                 "ordinal": rec_ordinal,
                                 "waited_secs": 5.0}) + "\n")

    def test_earlier_ordinal_is_not_late_ack(self):
        self.seed_acked_ordinal(rec_ordinal=1, acked_ordinal=4)
        out = self.run_stats()
        self.assertEqual(out["anomalies"], [])
        self.assertIsNone(out["median_ack_delay_secs"])

    def test_same_ordinal_still_late_ack(self):
        self.seed_acked_ordinal(rec_ordinal=4, acked_ordinal=4)
        out = self.run_stats()
        self.assertEqual([a["kind"] for a in out["anomalies"]], ["late_ack"])

    def test_newer_ordinal_than_ack_is_unacked(self):
        self.seed_acked_ordinal(rec_ordinal=5, acked_ordinal=4)
        out = self.run_stats()
        self.assertEqual([a["kind"] for a in out["anomalies"]],
                         ["unacked_handoff"])


class NoWaiterClassification(StatsCase):
    """2000-01-01: 機械化前・lease有りの no_waiter 誤検知対策。"""

    def seed_no_waiter(self, registered_at, lease=None):
        self.write_json("watch-ledger.json", {"entries": [{
            "thread_id": TID, "label": "x",
            "registered_at": iso(registered_at),
            "acked_at": iso(registered_at + timedelta(minutes=3)),
            "acked_ordinal": 1, "origin": "main",
            "delivery_mode": "user_waiting"}]})
        if lease is not None:
            self.write_json(f"fast-wait-{TID}.json", lease)

    def test_pre_mechanize_without_issued_record_is_info(self):
        _orig = fs.MECHANIZE_FROM
        fs.MECHANIZE_FROM = now() - timedelta(hours=1)
        self.addCleanup(setattr, fs, "MECHANIZE_FROM", _orig)
        reg = fs.MECHANIZE_FROM - timedelta(hours=1)
        self.seed_no_waiter(reg)
        out = self.run_stats()
        self.assertEqual(out["no_waiter_count"], 0)
        self.assertEqual([i["kind"] for i in out["info"]],
                         ["no_waiter_pre_mechanize"])

    def test_lease_present_is_not_no_waiter(self):
        reg = now() - timedelta(hours=2)
        self.seed_no_waiter(reg, lease={
            "pid": 1, "thread_id": TID, "state": "expired",
            "started_at": iso(reg + timedelta(seconds=3)),
            "expired_reason": "stale_heartbeat"})
        out = self.run_stats()
        self.assertEqual(out["no_waiter_count"], 0)
        self.assertEqual([i["kind"] for i in out["info"]],
                         ["waiter_lease_no_delivery"])

    def test_post_mechanize_no_lease_stays_no_waiter(self):
        reg = now() - timedelta(hours=2)
        self.seed_no_waiter(reg)
        out = self.run_stats()
        self.assertEqual(out["no_waiter_count"], 1)



# ---------------------------------------------------------------------------
# 2. 新規: expire_stale_leases.py
# ---------------------------------------------------------------------------
class ExpireStaleLeases(StateDirCase):

    def setUp(self):
        super().setUp()
        sys.modules.pop("expire_stale_leases", None)
        self.ex = importlib.import_module("expire_stale_leases")

    def lease(self, hb_age, state="waiting", tid=TID, **extra):
        d = {"pid": 4242, "thread_id": tid, "label": "x", "origin": "o",
             "state": state, "started_at": iso(now() - timedelta(hours=1)),
             "heartbeat_at": iso(now() - timedelta(seconds=hb_age))}
        d.update(extra)
        self.write_json(f"fast-wait-{tid}.json", d)
        return d

    def run_main(self, *args):
        with mock.patch.object(sys, "argv", ["expire_stale_leases.py", *args]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            rc = self.ex.main()
        return rc, json.loads(out.getvalue())

    def test_threshold_is_max_of_three_heartbeats_and_300(self):
        self.assertEqual(self.ex.threshold_secs(), 300)
        with mock.patch.object(ww, "POLL_WAIT", 200):
            self.assertEqual(self.ex.threshold_secs(), 600)

    def test_stale_waiting_lease_becomes_expired(self):
        self.lease(hb_age=301)
        rc, out = self.run_main()
        self.assertEqual(rc, 0)
        lease = self.read_json(f"fast-wait-{TID}.json")
        self.assertEqual(lease["state"], "expired")
        self.assertIn("expired_at", lease)
        self.assertEqual(lease["expired_reason"], "stale_heartbeat")
        self.assertEqual(out["expired"], [TID])
        self.assertIsNone(wa.fastpath_lease(TID))

    def test_fresh_waiting_lease_is_untouched(self):
        original = self.lease(hb_age=299)
        rc, out = self.run_main()
        self.assertEqual(self.read_json(f"fast-wait-{TID}.json"), original)
        self.assertEqual(out["expired"], [])

    def test_other_states_are_untouched(self):
        for i, state in enumerate(["handed_off", "failed", "expired"]):
            tid = f"00000000-0000-4000-8000-00000000000{i}"
            self.lease(hb_age=9999, state=state, tid=tid)
        before = {n: self.read_json(n) for n in os.listdir(self.state)}
        rc, out = self.run_main()
        after = {n: self.read_json(n) for n in os.listdir(self.state)}
        self.assertEqual(before, after)
        self.assertEqual(out["expired"], [])

    def test_unreadable_or_incomplete_leases_are_left_alone(self):
        # 壊れた lease は第2層が fail-closed で扱う。ここでは触らない。
        bad = os.path.join(self.state, "fast-wait-bad.json")
        open(bad, "w").write("{not json")
        self.write_json("fast-wait-nohb.json",
                        {"state": "waiting", "pid": 1})
        self.write_json("fast-wait-notdict.json", ["x"])
        rc, out = self.run_main()
        self.assertEqual(rc, 0)
        self.assertEqual(open(bad).read(), "{not json")
        self.assertEqual(self.read_json("fast-wait-nohb.json")["state"],
                         "waiting")
        self.assertEqual(out["expired"], [])

    def test_dry_run_changes_nothing(self):
        original = self.lease(hb_age=1000)
        rc, out = self.run_main("--dry-run")
        self.assertEqual(self.read_json(f"fast-wait-{TID}.json"), original)
        self.assertEqual(out["expired"], [TID])
        self.assertTrue(out["dry_run"])

    def test_never_resends_or_spawns_anything(self):
        # 配送は第2層の担当。このスクリプトは lease を書き換えるだけ。
        self.lease(hb_age=1000)
        with mock.patch("subprocess.run", side_effect=AssertionError), \
                mock.patch("subprocess.Popen", side_effect=AssertionError), \
                mock.patch("urllib.request.urlopen",
                           side_effect=AssertionError):
            rc, out = self.run_main()
        self.assertEqual(out["expired"], [TID])

    def test_lease_refreshed_after_scan_is_not_overwritten(self):
        # 走査から書き込みまでの間に生きた waiter が heartbeat を更新
        # していたら、expired で上書きしない（再読み込みで確認する）。
        self.lease(hb_age=1000)
        fresh = {"pid": 4242, "thread_id": TID, "state": "waiting",
                 "heartbeat_at": iso(now())}
        real_load = self.ex.load_lease
        calls = {"n": 0}

        def load(path):
            calls["n"] += 1
            if calls["n"] == 1:
                return real_load(path)
            return fresh

        with mock.patch.object(self.ex, "load_lease", side_effect=load):
            rc, out = self.run_main()
        self.assertEqual(self.read_json(f"fast-wait-{TID}.json")["state"],
                         "waiting")
        self.assertEqual(out["expired"], [])

    def test_missing_state_dir_is_not_an_error(self):
        with mock.patch.object(wa, "STATE_DIR",
                               os.path.join(self.state, "nope")):
            rc, out = self.run_main()
        self.assertEqual(rc, 0)
        self.assertEqual(out["expired"], [])


# ---------------------------------------------------------------------------
# 1. bridges.py: create / dispatch の成功分岐での自動登録（代替案B: waiter は起動しない）
# ---------------------------------------------------------------------------
import bridges  # noqa: E402

CRID = "muse-test-0001"


class BridgesAutoWatch(StateDirCase):

    def setUp(self):
        super().setUp()
        self.runs = []     # subprocess.run の呼び出し
        self.spawns = []   # subprocess.Popen の呼び出し
        self.register_rc = 0
        self.spawn_error = None
        self.responses = {}
        self.brief = os.path.join(self.state, "brief.md")
        # ブリーフは t3check の機械検査を通る形にする（2000-01-01の
        # bridges.py 統合で create 送信前に brief 検査が自動実行される
        # ため。このクラスの主題は完了監視の自動登録で、ブリーフ本文は
        # 付随物）。送信後照合が通るよう、送信文面をそのまま user
        # メッセージとして返す応答も用意する。
        brief_text = (
            "材料の所在： <host-root>/work/dev/m\n\n"
            "## 本人の指示原文\n\nテスト用の指示文面。\n\n"
            "## 目的\nx\n\n## 制約\nx\n\n## 完了条件\nx\n")
        open(self.brief, "w").write(brief_text)
        self.responses[f"/thread/{TID}/messages"] = {
            "messages": [{"role": "user", "text": brief_text}]}
        self.stderr = io.StringIO()

        def fake_call(kind, path, body=None, timeout=180):
            r = self.responses.get(path)
            if isinstance(r, BaseException):
                raise r
            if callable(r):
                return r(body)
            return r if r is not None else {}

        def fake_run(cmd, *a, **kw):
            self.runs.append((list(cmd), kw))
            return mock.Mock(returncode=self.register_rc, stdout="", stderr="")

        def fake_popen(cmd, *a, **kw):
            if self.spawn_error:
                raise self.spawn_error
            self.spawns.append((list(cmd), kw))
            return mock.Mock(pid=1)

        patches = [
            mock.patch.object(bridges, "call", fake_call),
            mock.patch.object(bridges, "_journal", lambda rec: None),
            mock.patch.object(bridges, "_circuit_gate",
                              lambda *a, **k: None),
            mock.patch.object(bridges, "_warn_if_stale_continuation",
                              lambda tid: None),
            mock.patch.object(bridges, "_WATCH_STATE_DIR", self.state, create=True),
            mock.patch.object(subprocess, "run", fake_run),
            mock.patch.object(subprocess, "Popen", fake_popen),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_bridges(self, argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["bridges.py", *argv]), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(self.stderr):
            bridges.main()
        return out.getvalue()

    def create_argv(self, *extra):
        return ["t3", "create", "--project", "p1", "--title", "My Job",
                "--instance", "<provider-a>Agent", "--model", "<provider-a>-<light-model>",
                "--file", self.brief, "--task", "implementation",
                "--budget-profile", "exec-standard",
                "--client-request-id", CRID, *extra]

    def dispatch_argv(self, *extra):
        return ["t3", "dispatch", TID, "--file", self.brief,
                "--kind", "continuation", *extra]

    def set_create(self, resp):
        if isinstance(resp, dict) and resp.get("thread_id"):
            resp = {"effort_verified": True, **resp}  # 実在の effort 往復を省く
        self.responses["/thread/create"] = resp

    def set_dispatch(self, resp, latest=None, runs_error=None):
        self.responses[f"/thread/{TID}/runs"] = (
            runs_error if runs_error is not None
            else {"latest": latest if latest is not None
                  else {"ordinal": 3, "status": "completed",
                        "provider": "<provider-a>Agent"}})
        self.responses[f"/thread/{TID}/dispatch"] = resp

    def register_calls(self):
        return [c for c, _ in self.runs
                if len(c) > 2 and c[2] == "register"]

    # --- create ---
    def test_create_success_registers_and_never_spawns(self):
        # 代替案B（2000-01-01 本人決定）: bridges.py は register だけを
        # 自動化し、waiter は起動しない。切り離し waiter の出力は誰にも
        # 届かないためで、前景 waiter は派遣元チャットの担当に残す。
        self.set_create({"ok": True, "thread_id": TID,
                         "effort_verified": True})
        self.run_bridges(self.create_argv())
        regs = self.register_calls()
        self.assertEqual(len(regs), 1)
        cmd = regs[0]
        self.assertTrue(cmd[1].endswith("watch_ack.py"))
        self.assertEqual(cmd[3:5], [TID, "My Job"])
        self.assertEqual(cmd[cmd.index("--run-key") + 1], f"cr:{CRID}")
        self.assertEqual(self.spawns, [])

    def test_create_failure_without_thread_id_does_nothing(self):
        self.set_create({"error": "nope"})
        self.run_bridges(self.create_argv())
        self.assertEqual((self.runs, self.spawns), ([], []))

    def test_create_http_error_does_nothing(self):
        self.set_create(SystemExit("error: HTTP 500"))
        with self.assertRaises(SystemExit):
            self.run_bridges(self.create_argv())
        self.assertEqual((self.runs, self.spawns), ([], []))

    def test_create_ok_false_does_nothing(self):
        self.set_create({"ok": False, "thread_id": TID})
        self.run_bridges(self.create_argv())
        self.assertEqual((self.runs, self.spawns), ([], []))

    def test_create_no_wait_registers_but_does_not_spawn(self):
        self.set_create({"ok": True, "thread_id": TID})
        self.run_bridges(self.create_argv("--no-wait"))
        self.assertEqual(len(self.register_calls()), 1)
        self.assertEqual(self.spawns, [])

    def test_create_deduped_registers_idempotently_but_no_second_waiter(self):
        # 再実行で同じスレッドが返った場合、前回の waiter が既に終端を
        # 手渡し済みかもしれない。新しい waiter は同じ報告を再配送する。
        self.set_create({"ok": True, "thread_id": TID, "deduped": True})
        self.run_bridges(self.create_argv())
        regs = self.register_calls()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0][regs[0].index("--run-key") + 1],
                         f"cr:{CRID}")
        self.assertEqual(self.spawns, [])

    def test_origin_and_label_options_are_passed_through(self):
        self.set_create({"ok": True, "thread_id": TID})
        self.run_bridges(self.create_argv("--origin", "chat-9",
                                          "--watch-label", "custom"))
        reg = self.register_calls()[0]
        self.assertEqual(reg[3:5], [TID, "custom"])
        self.assertEqual(reg[reg.index("--origin") + 1], "chat-9")
        self.assertEqual(self.spawns, [])

    # --- dispatch ---
    def test_dispatch_success_uses_pre_dispatch_ordinal(self):
        self.set_dispatch({"ok": True})
        self.run_bridges(self.dispatch_argv())
        regs = self.register_calls()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0][regs[0].index("--run-key") + 1],
                         f"run:{TID}:4")
        self.assertEqual(self.spawns, [])

    def test_dispatch_failure_does_nothing(self):
        self.set_dispatch(SystemExit("error: HTTP 409"))
        with self.assertRaises(SystemExit):
            self.run_bridges(self.dispatch_argv())
        self.assertEqual((self.runs, self.spawns), ([], []))

    def test_dispatch_ok_false_does_nothing(self):
        self.set_dispatch({"ok": False, "error": "busy"})
        self.run_bridges(self.dispatch_argv())
        self.assertEqual((self.runs, self.spawns), ([], []))

    def test_dispatch_no_wait_registers_only(self):
        self.set_dispatch({"ok": True})
        self.run_bridges(self.dispatch_argv("--no-wait"))
        self.assertEqual(len(self.register_calls()), 1)
        self.assertEqual(self.spawns, [])

    def test_dispatch_unknown_pre_ordinal_registers_but_no_waiter(self):
        # 派遣前の ordinal が読めないと、古い終端 run を新しい報告として
        # 手渡す危険がある。waiter は付けず、第2層に任せる。
        self.set_dispatch({"ok": True}, runs_error=OSError("timed out"))
        self.run_bridges(self.dispatch_argv())
        self.assertEqual(len(self.register_calls()), 1)
        self.assertEqual(self.spawns, [])

    def test_dispatch_thread_without_runs_starts_from_zero(self):
        self.set_dispatch({"ok": True}, latest={})
        self.run_bridges(self.dispatch_argv())
        self.assertEqual(len(self.register_calls()), 1)
        self.assertEqual(self.spawns, [])

    def test_dispatch_keeps_existing_ledger_label(self):
        self.write_json("watch-ledger.json", {"entries": [
            {"thread_id": TID, "label": "PR impl", "acked_at": None}]})
        self.set_dispatch({"ok": True})
        self.run_bridges(self.dispatch_argv("--work-key", "repo#9"))
        self.assertEqual(self.register_calls()[0][4], "PR impl")

    def test_dispatch_label_falls_back_to_work_key(self):
        self.set_dispatch({"ok": True})
        self.run_bridges(self.dispatch_argv("--work-key", "repo#9"))
        self.assertEqual(self.register_calls()[0][4], "repo#9")

    def test_option_without_value_fails_before_anything_is_sent(self):
        sent = []
        self.responses["/thread/create"] = lambda body: sent.append(body) or {}
        with self.assertRaises(SystemExit):
            self.run_bridges(self.create_argv("--origin"))
        self.assertEqual(sent, [])

    # --- 失敗の扱い ---
    def test_register_failure_skips_waiter_and_keeps_command_successful(self):
        self.register_rc = 1
        self.set_create({"ok": True, "thread_id": TID})
        out = self.run_bridges(self.create_argv())
        self.assertEqual(self.spawns, [])
        self.assertIn(TID, out)  # 派遣結果の出力は従来どおり
        self.assertIn("warning", self.stderr.getvalue().lower())

    def test_spawn_is_never_attempted_even_if_popen_would_fail(self):
        # 代替案B: bridges.py は waiter を起動しないため、Popen が
        # 落ちる状況でも派遣はそのまま成功する（警告すら要らない）。
        self.spawn_error = OSError("no exec")
        self.set_create({"ok": True, "thread_id": TID})
        out = self.run_bridges(self.create_argv())
        self.assertIn(TID, out)
        self.assertEqual(self.spawns, [])

    def test_watch_summary_goes_to_stderr_not_stdout(self):
        # 標準出力は JSON のまま（既存の呼び出し側が解析している）。
        # 2000-01-01 機械化で fastpath キーが先頭に入る仕様に変わったため、
        # 「fastpath が stdout に無い」ではなく「JSON として解析でき、
        # thread_id と fastpath の両方が取れる」ことを固定する。
        self.set_create({"ok": True, "thread_id": TID})
        out = self.run_bridges(self.create_argv())
        first, _ = json.JSONDecoder().raw_decode(out)
        self.assertEqual(first["thread_id"], TID)
        self.assertIn("fastpath", first)

    def test_characterization_create_output_unchanged(self):
        # 特性テスト: 登録や起動の有無にかかわらず、応答 JSON は出る。
        self.set_create({"ok": True, "thread_id": TID})
        out = self.run_bridges(self.create_argv("--no-wait"))
        first, _ = json.JSONDecoder().raw_decode(out)
        self.assertEqual(first["thread_id"], TID)



# ---------------------------------------------------------------------------
# waiter 起動忘れ催促（2000-01-01）
# ---------------------------------------------------------------------------
class WaiterNudges(StateDirCase):
    def setUp(self):
        super().setUp()
        self.t0 = now()

    def issued(self, age_secs=600, **kw):
        rec = {"ts": iso(self.t0 - timedelta(seconds=age_secs)),
               "thread_id": TID, "required": True, "origin": "chat-x",
               "origin_missing": False, "waiter_cmd_issued": True,
               "waiter_cmd": "python3 watch_wait.py --thread " + TID,
               "verify_cmd": "python3 watch_wait.py --check-lease",
               "after_ordinal": 2, "label": "job"}
        rec.update(kw)
        with open(os.path.join(self.state, "fastpath-issued.jsonl"),
                  "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec

    def entry(self, **kw):
        e = {"thread_id": TID, "label": "job", "origin": "chat-x",
             "delivery_mode": "user_waiting",
             "registered_at": iso(self.t0 - timedelta(seconds=700))}
        e.update(kw)
        return e

    def nudges(self, entries=None, fetched=None, dry=False, at=None):
        return wa.waiter_nudges(
            entries if entries is not None else [self.entry()],
            fetched if fetched is not None else {TID: (3, 3, "running")},
            at or self.t0, dry)

    def test_unstarted_waiter_is_nudged_with_cmd(self):
        self.issued()
        out = self.nudges()
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["origin"], "chat-x")
        self.assertIn("watch_wait.py", out[0]["waiter_cmd"])
        self.assertEqual(out[0]["nudge_attempt"], 1)

    def test_grace_period_no_nudge(self):
        self.issued(age_secs=60)
        self.assertEqual(self.nudges(), [])

    def test_started_lease_no_nudge(self):
        self.issued()
        self.write_json(f"fast-wait-{TID}.json",
                        {"state": "waiting", "pid": 1,
                         "started_at": iso(self.t0
                                           - timedelta(seconds=500))})
        self.assertEqual(self.nudges(), [])

    def test_detached_lease_still_nudged(self):
        # detached waiter は手渡し経路にならないため前景は依然必要。
        self.issued()
        self.write_json(f"fast-wait-{TID}.json",
                        {"state": "waiting", "pid": 1, "detached": True,
                         "started_at": iso(self.t0
                                           - timedelta(seconds=500))})
        self.assertEqual(len(self.nudges()), 1)

    def test_delivery_record_no_nudge(self):
        self.issued()
        with open(os.path.join(self.state,
                               "fastpath-deliveries.jsonl"), "a") as fh:
            fh.write(json.dumps(
                {"ts": iso(self.t0 - timedelta(seconds=100)),
                 "thread_id": TID, "result": "skipped_cap"}) + "\n")
        self.assertEqual(self.nudges(), [])

    def test_terminal_no_nudge_layer2_delivers(self):
        self.issued()
        self.assertEqual(
            self.nudges(fetched={TID: (3, 3, "completed")}), [])

    def test_acked_no_nudge(self):
        self.issued()
        e = self.entry(acked_at=iso(self.t0), acked_ordinal=3)
        self.assertEqual(self.nudges(entries=[e]), [])

    def test_old_format_without_cmd_no_nudge(self):
        self.issued(waiter_cmd=None)
        self.assertEqual(self.nudges(), [])

    def test_repeat_interval_and_max(self):
        self.issued()
        self.assertEqual(len(self.nudges()), 1)
        # 直後の再判定は間隔内なので出ない
        self.assertEqual(self.nudges(), [])
        later = self.t0 + timedelta(seconds=wa.NUDGE_REPEAT_SECS + 1)
        out = self.nudges(at=later)
        self.assertEqual(out[0]["nudge_attempt"], 2)
        later2 = later + timedelta(seconds=wa.NUDGE_REPEAT_SECS + 1)
        self.assertEqual(self.nudges(at=later2)[0]["nudge_attempt"], 3)
        later3 = later2 + timedelta(seconds=wa.NUDGE_REPEAT_SECS + 1)
        self.assertEqual(self.nudges(at=later3), [])  # 最大3回

    def test_dry_run_does_not_consume(self):
        self.issued()
        self.assertEqual(len(self.nudges(dry=True)), 1)
        self.assertFalse(os.path.exists(
            os.path.join(self.state, "fastpath-nudges.json")))
        self.assertEqual(self.nudges()[0]["nudge_attempt"], 1)

if __name__ == "__main__":
    unittest.main()
