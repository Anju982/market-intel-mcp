"""News sentiment through an Ollama decision model."""

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.ai_provider import AIClient
from app.core.nlp_service import QUESTIONS, SECTORS, NLPService

# Taken at import, before conftest stubs the method out.
REAL_DECIDE = AIClient.decide

ANSWERS = {
    "sentiment": {"type": "choice", "choice": "positive", "probabilities": {"positive": 0.9, "negative": 0.1}},
    "sector": {"type": "choice", "choice": "Energy", "probabilities": {"Energy": 1.0}},
}


def _response(status: int, body: dict) -> httpx.Response:
    return httpx.Response(status, text=json.dumps(body), request=httpx.Request("POST", "https://ollama.com"))


def test_needs_an_ollama_key():
    with pytest.raises(ValueError, match="OLLAMA_API_KEY is not configured"):
        NLPService(AIClient(ollama_api_key=""))


@pytest.mark.asyncio
async def test_one_request_gives_sentiment_and_sector(monkeypatch):
    monkeypatch.setattr(AIClient, "decide", REAL_DECIDE)
    monkeypatch.delenv("OLLAMA_DECISION_MODEL", raising=False)
    post = AsyncMock(return_value=_response(200, {"answers": ANSWERS}))
    with patch("httpx.AsyncClient.post", post):
        sentiment, sector = await NLPService(AIClient(ollama_api_key="key", ollama_base_url="https://host/")).analyze(
            "Oil prices surge"
        )

    assert (sentiment, sector) == ({"label": "positive", "score": 0.9}, "Energy")
    post.assert_awaited_once()
    assert post.await_args.args == ("https://host/v1/systemone",)
    assert post.await_args.kwargs["headers"] == {"Authorization": "Bearer key"}
    assert post.await_args.kwargs["json"] == {"model": "clef-2", "state": "Oil prices surge", "questions": QUESTIONS}


@pytest.mark.asyncio
async def test_model_can_be_chosen_in_the_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_DECISION_MODEL", "clef")
    assert AIClient().ollama_decision_model == "clef"


@pytest.mark.parametrize("status", [401, 402, 429, 500])
@pytest.mark.asyncio
async def test_failure_is_labelled_error_not_neutral(status, monkeypatch):
    monkeypatch.setattr(AIClient, "decide", REAL_DECIDE)
    post = AsyncMock(return_value=_response(status, {"error": "nope"}))
    with patch("httpx.AsyncClient.post", post):
        sentiment, sector = await NLPService(AIClient(ollama_api_key="key")).analyze("Oil prices surge")
    assert sentiment["label"] == "error"
    assert f"HTTP {status}" in sentiment["error"]
    assert sector == "General"


@pytest.mark.asyncio
async def test_blank_text_is_not_sent():
    sentiment, sector = await NLPService(AIClient(ollama_api_key="key")).analyze("  ")
    assert (sentiment["label"], sector) == ("neutral", "General")


def test_sectors_are_the_documented_ones():
    assert list(SECTORS) == ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics", "Geopolitics"]
