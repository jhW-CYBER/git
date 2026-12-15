import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from providers import ChatAPI, DEFAULT_CONFIG, endpoint_url, probe_tool, read_profiles


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self, limit):
        return json.dumps(self.payload).encode()[:limit]


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def open(self, req, timeout):
        self.requests.append((req, timeout))
        return Response(self.payload)


class ProviderTests(unittest.TestCase):
    def test_list_profiles_does_not_require_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn("deepseek", read_profiles())
            with self.assertRaisesRegex(ValueError, "DEEPSEEK_API_KEY"):
                ChatAPI.for_profile("online", "deepseek", DEFAULT_CONFIG)

    def test_local_rejects_remote_and_cloud_model(self):
        with self.assertRaisesRegex(ValueError, "回环"):
            endpoint_url("http://example.com/v1/chat/completions", "local")
        with self.assertRaisesRegex(ValueError, "转接"):
            ChatAPI.for_profile("local", "ollama", DEFAULT_CONFIG, "foo:cloud")

    def test_profile_mode_mismatch_never_falls_back(self):
        with self.assertRaisesRegex(ValueError, "不一致"):
            ChatAPI.for_profile("local", "deepseek")

    def test_https_and_no_auth_in_url(self):
        for url in ("http://example.com/chat/completions",
                    "https://user:pass@example.com/chat/completions",
                    "https://example.com/chat/completions?token=abc"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                endpoint_url(url, "online")

    def test_local_disables_proxy_and_never_sends_cloud_key(self):
        fake = FakeOpener({"choices": [{"message": {"content": "ok"}}]})
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fixture"}, clear=True):
            api = ChatAPI.for_profile("local", "ollama", model_override="local-test")
        with patch("providers.request.build_opener", return_value=fake) as build:
            api([{"role": "user", "content": "test"}], [])
        req, _ = fake.requests[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:11434/v1/chat/completions")
        self.assertIsNone(req.get_header("Authorization"))
        self.assertEqual(build.call_args.args[0].proxies, {})

    def test_named_online_profile_and_model_override(self):
        fake = FakeOpener({"choices": [{"message": {"content": "ok"}}]})
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fixture-auth"}, clear=True):
            api = ChatAPI.for_profile("online", "deepseek", model_override="test-model")
        with patch("providers.request.build_opener", return_value=fake):
            api([], [{"type": "function"}])
        req, _ = fake.requests[0]
        self.assertEqual(req.get_header("Authorization"), "Bearer fixture-auth")
        payload = json.loads(req.data)
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertEqual(payload["tool_choice"], "auto")

    def test_config_rejects_literal_key(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "profiles.json"
            p.write_text(json.dumps({"profiles": {"demo": {
                "mode": "online", "url": "https://example.com/chat/completions",
                "model": "m", "api_key": "do-not-write-secrets"}}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "额外字段"):
                read_profiles(p)

    def test_tool_probe_round_trip(self):
        def fake(messages, tools):
            if tools:
                return {"tool_calls": [{"id": "id1", "type": "function",
                                         "function": {"name": "tool_ping", "arguments": "{}"}}]}
            self.assertEqual(messages[-1]["tool_call_id"], "id1")
            return {"content": "PROBE_OK"}
        self.assertIn("通过", probe_tool(fake))
        with self.assertRaisesRegex(RuntimeError, "工具调用"):
            probe_tool(lambda *_: {"content": "not a call"})

