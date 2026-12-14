import base64
import json
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.ai_provider import (
    AIClient,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_VISION_MODEL,
    get_ai_client,
    parse_json_response,
    reset_ai_client,
)


class TestAIProvider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        for key in (
            "AI_PROVIDER",
            "OLLAMA_API_KEY",
            "OLLAMA_BASE_URL",
            "OLLAMA_MODEL",
            "OLLAMA_VISION_MODEL",
            "GEMINI_API_KEY",
            "GEMINI_MODEL",
        ):
            os.environ.pop(key, None)
        reset_ai_client()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_backup)
        reset_ai_client()

    def test_provider_selection_and_defaults(self):
        client = AIClient(ollama_api_key="ol_key")
        self.assertEqual(client.provider, "ollama")
        self.assertEqual(client.active_model, DEFAULT_OLLAMA_MODEL)
        self.assertEqual(client.active_vision_model, DEFAULT_OLLAMA_VISION_MODEL)
        self.assertTrue(client.is_configured())

        # Explicit provider selection overrides available keys
        client_explicit = AIClient(provider="ollama", gemini_api_key="gem_key")
        self.assertEqual(client_explicit.provider, "ollama")
        self.assertFalse(client_explicit.is_configured())

        # Auto-selects gemini if only gemini key is provided
        client_gem = AIClient(gemini_api_key="gem_key")
        self.assertEqual(client_gem.provider, "gemini")
        self.assertEqual(client_gem.active_model, DEFAULT_GEMINI_MODEL)

    def test_runtime_provider_switching(self):
        os.environ["OLLAMA_API_KEY"] = "ol_key"
        client = get_ai_client()
        self.assertEqual(client.provider, "ollama")

        status = client.select_provider("ollama", model="gemma4:31b", vision_model="qwen3-vl:cloud")
        self.assertEqual(status["provider"], "ollama")
        self.assertEqual(status["model"], "gemma4:31b")
        self.assertEqual(status["vision_model"], "qwen3-vl:cloud")

        status_gem = client.select_provider("gemini", model="gemini-2.5-pro")
        self.assertEqual(status_gem["provider"], "gemini")
        self.assertEqual(status_gem["model"], "gemini-2.5-pro")

        with self.assertRaises(ValueError):
            client.select_provider("unknown_provider")

    def test_parse_json_response_strips_markdown_fences(self):
        raw = '```json\n{"symbol": "GOLD", "confidence": "high"}\n```'
        parsed = parse_json_response(raw)
        self.assertEqual(parsed, {"symbol": "GOLD", "confidence": "high"})

    async def test_ollama_cloud_generate_text_payload(self):
        client = AIClient(
            provider="ollama",
            ollama_api_key="secret-ollama-key",
            ollama_base_url="https://ollama.com/",
            ollama_model="gpt-oss:120b",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {"message": {"content": '{"symbol": "BTC"}'}}

        mock_http = AsyncMock()
        mock_http.post.return_value = mock_response
        mock_http.__aenter__.return_value = mock_http
        mock_http.__aexit__.return_value = False

        with patch("app.core.ai_provider.httpx.AsyncClient", return_value=mock_http):
            out = await client.generate_text(
                prompt="Resolve Bitcoin",
                system_prompt="Be concise",
                json_mode=True,
            )

        self.assertEqual(out, '{"symbol": "BTC"}')
        mock_http.post.assert_awaited_once()
        call_args = mock_http.post.call_args
        self.assertEqual(call_args.args[0], "https://ollama.com/api/chat")
        self.assertEqual(call_args.kwargs["headers"]["Authorization"], "Bearer secret-ollama-key")
        self.assertEqual(call_args.kwargs["json"]["model"], "gpt-oss:120b")
        self.assertEqual(call_args.kwargs["json"]["format"], "json")
        self.assertFalse(call_args.kwargs["json"]["stream"])
        self.assertEqual(
            call_args.kwargs["json"]["messages"],
            [
                {"role": "system", "content": "Be concise"},
                {"role": "user", "content": "Resolve Bitcoin"},
            ],
        )

    async def test_ollama_cloud_generate_vision_payload(self):
        client = AIClient(
            provider="ollama",
            ollama_api_key="secret-ollama-key",
            ollama_vision_model="qwen3-vl:235b-cloud",
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(b"fake-png-bytes")
            tmp_path = tmp.name

        try:
            mock_response = MagicMock()
            mock_response.raise_for_status = MagicMock()
            mock_response.json.return_value = {"message": {"content": '{"direction": "BULLISH"}'}}

            mock_http = AsyncMock()
            mock_http.post.return_value = mock_response
            mock_http.__aenter__.return_value = mock_http
            mock_http.__aexit__.return_value = False

            with patch("app.core.ai_provider.httpx.AsyncClient", return_value=mock_http):
                out = await client.generate_vision("Analyze chart", tmp_path, json_mode=True)

            self.assertEqual(out, '{"direction": "BULLISH"}')
            call_args = mock_http.post.call_args
            payload = call_args.kwargs["json"]
            self.assertEqual(payload["model"], "qwen3-vl:235b-cloud")
            self.assertEqual(payload["format"], "json")
            expected_b64 = base64.b64encode(b"fake-png-bytes").decode("utf-8")
            self.assertEqual(payload["messages"][0]["images"], [expected_b64])
        finally:
            os.remove(tmp_path)

    async def test_list_ollama_models(self):
        client = AIClient(provider="ollama", ollama_api_key="secret-ollama-key")
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "models": [{"name": "gpt-oss:120b"}, {"name": "qwen3-vl:235b-cloud"}]
        }

        mock_http = AsyncMock()
        mock_http.get.return_value = mock_response
        mock_http.__aenter__.return_value = mock_http
        mock_http.__aexit__.return_value = False

        with patch("app.core.ai_provider.httpx.AsyncClient", return_value=mock_http):
            models = await client.list_ollama_models()

        self.assertEqual([m["name"] for m in models], ["gpt-oss:120b", "qwen3-vl:235b-cloud"])
        call_args = mock_http.get.call_args
        self.assertEqual(call_args.args[0], "https://ollama.com/api/tags")
        self.assertEqual(call_args.kwargs["headers"]["Authorization"], "Bearer secret-ollama-key")


if __name__ == "__main__":
    unittest.main()
