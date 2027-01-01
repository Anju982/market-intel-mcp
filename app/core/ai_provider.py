import asyncio
import base64
import json
import logging
import os
import re
from typing import Any

import httpx
from PIL import Image

try:
    from google import genai
    from google.genai import types as genai_types

    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    genai_types = None
    GENAI_AVAILABLE = False

logger = logging.getLogger(__name__)

SUPPORTED_PROVIDERS = ("ollama", "gemini")
DEFAULT_OLLAMA_BASE_URL = "https://ollama.com"
DEFAULT_OLLAMA_MODEL = "gpt-oss:120b"
DEFAULT_OLLAMA_VISION_MODEL = "qwen3-vl:235b-cloud"
DEFAULT_OLLAMA_DECISION_MODEL = "clef-2"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def parse_json_response(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM response, stripping optional markdown fences."""
    if not raw_text:
        raise ValueError("Empty response from AI model")

    cleaned = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        obj_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if obj_match:
            return json.loads(obj_match.group(0))
        raise


class AIClient:
    """Unified async AI client supporting Ollama Cloud API and Google Gemini."""

    def __init__(
        self,
        provider: str | None = None,
        ollama_api_key: str | None = None,
        ollama_base_url: str | None = None,
        ollama_model: str | None = None,
        ollama_vision_model: str | None = None,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
    ):
        self.ollama_api_key = ollama_api_key if ollama_api_key is not None else os.getenv("OLLAMA_API_KEY")
        raw_base = (
            ollama_base_url if ollama_base_url is not None else os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        )
        self.ollama_base_url = (raw_base or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
        self.ollama_model = (
            ollama_model if ollama_model is not None else os.getenv("OLLAMA_MODEL")
        ) or DEFAULT_OLLAMA_MODEL
        self.ollama_vision_model = (
            ollama_vision_model if ollama_vision_model is not None else os.getenv("OLLAMA_VISION_MODEL")
        ) or DEFAULT_OLLAMA_VISION_MODEL
        self.ollama_decision_model = os.getenv("OLLAMA_DECISION_MODEL") or DEFAULT_OLLAMA_DECISION_MODEL

        self.gemini_api_key = gemini_api_key if gemini_api_key is not None else os.getenv("GEMINI_API_KEY")
        self.gemini_model = (
            gemini_model if gemini_model is not None else os.getenv("GEMINI_MODEL")
        ) or DEFAULT_GEMINI_MODEL
        self.gemini_client = None
        self._init_gemini_client()

        raw_provider = provider if provider is not None else os.getenv("AI_PROVIDER")
        self.provider = self._resolve_initial_provider(raw_provider)

        if not self.is_configured():
            logger.warning(self.missing_key_message())

    def _init_gemini_client(self) -> None:
        if self.gemini_api_key and GENAI_AVAILABLE:
            self.gemini_client = genai.Client(api_key=self.gemini_api_key)
        else:
            self.gemini_client = None

    def _resolve_initial_provider(self, raw_provider: str | None) -> str:
        if raw_provider and raw_provider.strip():
            normalized = raw_provider.strip().lower()
            if normalized in SUPPORTED_PROVIDERS:
                return normalized
            logger.warning(f"Unknown AI_PROVIDER '{raw_provider}'. Falling back to 'ollama'.")
            return "ollama"

        if self.ollama_api_key:
            return "ollama"
        if self.gemini_api_key:
            return "gemini"
        return "ollama"

    @property
    def active_model(self) -> str:
        return self.ollama_model if self.provider == "ollama" else self.gemini_model

    @property
    def active_vision_model(self) -> str:
        return self.ollama_vision_model if self.provider == "ollama" else self.gemini_model

    def is_configured(self, provider: str | None = None) -> bool:
        target = (provider or self.provider).lower()
        if target == "ollama":
            return bool(self.ollama_api_key)
        if target == "gemini":
            return self.gemini_client is not None
        return False

    def missing_key_message(self, provider: str | None = None) -> str:
        target = (provider or self.provider).lower()
        if target == "ollama":
            return "OLLAMA_API_KEY is not configured in the environment."
        if target == "gemini":
            return "GEMINI_API_KEY is not configured in the environment."
        return f"Unsupported AI provider: {target}"

    def select_provider(
        self,
        provider: str,
        model: str | None = None,
        vision_model: str | None = None,
    ) -> dict[str, Any]:
        """Switch active AI provider and optionally update its model(s) at runtime."""
        normalized = (provider or "").strip().lower()
        if normalized not in SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported AI provider '{provider}'. Choose one of: {', '.join(SUPPORTED_PROVIDERS)}")

        self.provider = normalized
        if normalized == "ollama":
            if model:
                self.ollama_model = model.strip()
            if vision_model:
                self.ollama_vision_model = vision_model.strip()
        elif normalized == "gemini":
            if model:
                self.gemini_model = model.strip()
            self._init_gemini_client()

        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.active_model,
            "vision_model": self.active_vision_model,
            "configured": self.is_configured(),
            "available_providers": {
                "ollama": {
                    "configured": self.is_configured("ollama"),
                    "base_url": self.ollama_base_url,
                    "model": self.ollama_model,
                    "vision_model": self.ollama_vision_model,
                },
                "gemini": {
                    "configured": self.is_configured("gemini"),
                    "model": self.gemini_model,
                },
            },
        }

    async def _ollama_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        json_mode: bool = False,
    ) -> str:
        if not self.ollama_api_key:
            raise RuntimeError(self.missing_key_message("ollama"))

        url = f"{self.ollama_base_url}/api/chat"
        headers = {
            "Authorization": f"Bearer {self.ollama_api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"

        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(f"Ollama Cloud API error: {data['error']}")

        content = data.get("message", {}).get("content") if isinstance(data, dict) else None
        if not content:
            raise RuntimeError(f"Empty response from Ollama Cloud model '{model}'")
        return content

    async def decide(self, state: str, questions: dict[str, Any]) -> dict[str, Any]:
        """Answer typed questions about a text with an Ollama decision model.

        Only Ollama offers these, so the Ollama key is needed whichever provider
        is active for text generation.
        """
        if not self.ollama_api_key:
            raise RuntimeError(self.missing_key_message("ollama"))

        model = self.ollama_decision_model
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.ollama_base_url}/v1/systemone",
                headers={"Authorization": f"Bearer {self.ollama_api_key}"},
                json={"model": model, "state": state, "questions": questions},
            )
        if resp.is_error:
            raise RuntimeError(f"Ollama model '{model}' returned HTTP {resp.status_code}: {resp.text[:200]}")
        return resp.json()["answers"]

    async def list_ollama_models(self) -> list[dict[str, Any]]:
        """Fetch available models from Ollama Cloud /api/tags."""
        url = f"{self.ollama_base_url}/api/tags"
        headers: dict[str, str] = {}
        if self.ollama_api_key:
            headers["Authorization"] = f"Bearer {self.ollama_api_key}"

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        return data.get("models", []) if isinstance(data, dict) else []

    async def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        json_mode: bool = False,
        model: str | None = None,
    ) -> str:
        """Generate text using the active AI provider."""
        if self.provider == "ollama":
            messages: list[dict[str, Any]] = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            return await self._ollama_chat(
                messages=messages,
                model=model or self.ollama_model,
                json_mode=json_mode,
            )

        if not self.gemini_client:
            raise RuntimeError(self.missing_key_message("gemini"))

        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        config = (
            genai_types.GenerateContentConfig(response_mime_type="application/json")
            if json_mode and genai_types is not None
            else None
        )

        def _call():
            kwargs: dict[str, Any] = {
                "model": model or self.gemini_model,
                "contents": full_prompt,
            }
            if config is not None:
                kwargs["config"] = config
            return self.gemini_client.models.generate_content(**kwargs)

        response = await asyncio.to_thread(_call)
        return response.text

    async def generate_vision(
        self,
        prompt: str,
        image_path: str,
        json_mode: bool = False,
        model: str | None = None,
    ) -> str:
        """Analyze an image with a prompt using the active AI provider."""
        if self.provider == "ollama":
            with open(image_path, "rb") as f:
                image_b64 = base64.b64encode(f.read()).decode("utf-8")

            messages = [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [image_b64],
                }
            ]
            return await self._ollama_chat(
                messages=messages,
                model=model or self.ollama_vision_model,
                json_mode=json_mode,
            )

        if not self.gemini_client:
            raise RuntimeError(self.missing_key_message("gemini"))

        img = Image.open(image_path)
        config = (
            genai_types.GenerateContentConfig(response_mime_type="application/json")
            if json_mode and genai_types is not None
            else None
        )

        def _call():
            kwargs: dict[str, Any] = {
                "model": model or self.gemini_model,
                "contents": [prompt, img],
            }
            if config is not None:
                kwargs["config"] = config
            return self.gemini_client.models.generate_content(**kwargs)

        response = await asyncio.to_thread(_call)
        return response.text


_ai_client: AIClient | None = None


def get_ai_client() -> AIClient:
    global _ai_client
    if _ai_client is None:
        _ai_client = AIClient()
    return _ai_client


def reset_ai_client() -> None:
    global _ai_client
    _ai_client = None
