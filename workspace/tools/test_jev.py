#!/usr/bin/env python3
"""jev.py の経路と接続耐性のテスト。

実サービス相手では瞬断や制限を再現できないため、オープナと surrogate
適用をスタブに差し替えて検証する。対象スクリプトの差し替えは
JEV_SCRIPT（旧実装との比較用）で行う。
"""
import http.client
import importlib.util
import io
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.environ.get("DYNAMIC_CREDENTIALS_BIN", "<connector-setup-bin>"))

TOOLS = Path(__file__).resolve().parent
SCRIPT = os.environ.get("JEV_SCRIPT", str(TOOLS / "jev.py"))

OK_BODY = json.dumps({"answers": {}, "usage": {"cost": 0}}).encode("utf-8")
OFFICIAL_URL = "https://api.typesafe.ai/v1/systemone"


def load_jev():
    spec = importlib.util.spec_from_file_location("jev_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeResp:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return OK_BODY


def http_error(code):
    return urllib.error.HTTPError(
        "https://example.invalid/", code, "stub", None, io.BytesIO(b"detail"))


class StubOpen:
    """outcomes の列を順に返す。尽きたら最後の要素を繰り返す。

    呼び出しが上限を超えたら AssertionError を投げるのは、旧実装の
    無制限再帰リトライを有限時間で「失敗」として観測するため。
    実際に送られようとしたリクエストも記録し、経路とモデルの検証に使う。
    """

    def __init__(self, outcomes, guard=20):
        self.outcomes = outcomes
        self.guard = guard
        self.calls = 0
        self.requests = []

    def __call__(self, req, timeout=None):
        self.calls += 1
        self.requests.append(req)
        if self.calls > self.guard:
            raise AssertionError(f"open called {self.calls} times (unbounded retry?)")
        outcome = self.outcomes[min(self.calls - 1, len(self.outcomes) - 1)]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeOpener:
    def __init__(self, stub):
        self.stub = stub

    def open(self, req, timeout=None):
        return self.stub(req, timeout=timeout)


class SurrogateRecorder:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def __call__(self, request, credential_name, *, entry_name="access_token",
                 allowed_hosts):
        self.calls.append((credential_name, list(allowed_hosts)))
        if self.error is not None:
            raise self.error


class TestJevRoutesAndResilience(unittest.TestCase):
    def run_call(self, outcomes, env=None, surrogate=None):
        jev = load_jev()
        stub = StubOpen(outcomes)
        if surrogate is None:
            surrogate = SurrogateRecorder()
        with mock.patch.object(jev, "_OPENER", FakeOpener(stub)), \
                mock.patch.object(jev, "add_surrogate_to_request", surrogate), \
                mock.patch.object(jev.time, "sleep", lambda s: None), \
                mock.patch.dict(os.environ, env or {}, clear=False):
            if not env or "JEV_ROUTE" not in env:
                os.environ.pop("JEV_ROUTE", None)
            try:
                result = jev.call({"state": "s", "questions": {}})
                return ("return", result, stub, surrogate)
            except SystemExit as e:
                return ("exit", e.code, stub, surrogate)

    def test_disconnect_twice_then_success_official_route(self):
        kind, value, stub, surrogate = self.run_call([
            http.client.RemoteDisconnected("stub drop 1"),
            http.client.RemoteDisconnected("stub drop 2"),
            FakeResp(),
        ])
        self.assertEqual(kind, "return")
        self.assertIn("answers", value)
        self.assertEqual(stub.calls, 3)
        for req in stub.requests:
            self.assertEqual(req.full_url, OFFICIAL_URL)
            body = json.loads(req.data.decode("utf-8"))
            self.assertEqual(body["model"], "jev-1.13.0")
        self.assertEqual(len(surrogate.calls), 3)
        for name, hosts in surrogate.calls:
            self.assertEqual(name, "custom.host-typesafe")
            self.assertEqual(hosts, ["api.typesafe.ai"])

    def test_always_disconnect_exit3(self):
        kind, value, stub, _ = self.run_call([
            http.client.RemoteDisconnected("stub always down"),
        ])
        self.assertEqual(kind, "exit")
        self.assertEqual(value, 3)
        self.assertLessEqual(stub.calls, 4)

    def test_persistent_503_stops_at_limit_exit3(self):
        kind, value, stub, _ = self.run_call([http_error(503)])
        self.assertEqual(kind, "exit")
        self.assertEqual(value, 3)
        self.assertEqual(stub.calls, 4)

    def test_404_immediate_exit3_no_retry(self):
        kind, value, stub, _ = self.run_call([http_error(404)])
        self.assertEqual(kind, "exit")
        self.assertEqual(value, 3)
        self.assertEqual(stub.calls, 1)

    def test_surrogate_failure_exit3_without_http(self):
        jev = load_jev()
        DynamicCredentialError = jev.DynamicCredentialError
        surrogate = SurrogateRecorder(
            error=DynamicCredentialError("stub: no surrogate"))
        kind, value, stub, _ = self.run_call(
            [FakeResp()], surrogate=surrogate)
        self.assertEqual(kind, "exit")
        self.assertEqual(value, 3)
        self.assertEqual(stub.calls, 0)

if __name__ == "__main__":
    unittest.main()
