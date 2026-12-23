import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from ai_provider import EvrenRecommender, create_recommender, provider_info
from account_api import ApiError
from recommend import GeminiRecommender


class EvrenProviderTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "AI_PROVIDER": "evren", "EVREN_API_KEY": "test-secret",
            "EVREN_MODEL": "deepseek-v4.1-flash", "ONERSENE_AI": "on",
            "EVREN_BASE_URL": "https://evren-llmapi.ssyz.org.tr/v1",
        }))

    def response(self, content, finish="stop"):
        return io.BytesIO(json.dumps({"choices": [{"finish_reason": finish,
            "message": {"content": content}}]}).encode())

    def test_provider_selection_and_disabled_mode(self):
        self.assertIsInstance(create_recommender(), EvrenRecommender)
        self.assertEqual(provider_info()["recipient"], "EVREN")
        with patch.dict(os.environ, {"AI_PROVIDER": "gemini"}):
            self.assertIsInstance(create_recommender(), GeminiRecommender)
            self.assertEqual(provider_info()["recipient"], "Google")
        with patch.dict(os.environ, {"ONERSENE_AI": "off"}), patch("ai_provider.urlopen") as send:
            self.assertIsNone(EvrenRecommender()._json("system", {}, {}))
            send.assert_not_called()

    def test_json_request_keeps_schema(self):
        schema = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"]}
        with patch("ai_provider.urlopen", return_value=self.response('{"reply":"Merhaba"}')) as send:
            self.assertEqual(EvrenRecommender()._json("system", {"message": "Hi"}, schema), {"reply": "Merhaba"})
        request = send.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://evren-llmapi.ssyz.org.tr/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(body["response_format"]["json_schema"]["schema"], schema)
        self.assertEqual(body["model"], "deepseek-v4.1-flash")
        self.assertIs(body["thinking"], False)
        self.assertEqual(body["messages"][0], {"role": "system", "content": "system"})
        self.assertNotIn("test-secret", request.data.decode())

    def test_rejects_truncated_invalid_and_nonobject_json(self):
        for content, finish in [("{}", "length"), ("[]", "stop"), ("not json", "stop")]:
            with self.subTest(content=content, finish=finish), patch("ai_provider.urlopen", return_value=self.response(content, finish)):
                self.assertIsNone(EvrenRecommender()._json("system", {}, {}))

    def test_errors_do_not_leak_credentials_or_upstream_details(self):
        ai = EvrenRecommender()
        ai.require_ai = True
        for error in [HTTPError("https://example.test", 401, "test-secret", {}, None),
                      HTTPError("https://example.test", 429, "test-secret", {}, None),
                      URLError("test-secret"), TimeoutError("test-secret")]:
            with self.subTest(error=type(error).__name__), patch("ai_provider.urlopen", side_effect=error):
                with self.assertRaises(ApiError) as caught:
                    ai._json("system", {}, {})
                self.assertEqual(caught.exception.status, 502)
                self.assertNotIn("test-secret", json.dumps(caught.exception.body))
                self.assertIn("EVREN", caught.exception.body["message"])
