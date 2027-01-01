"""FinSense MCP client: transport, parsing and honest-failure behaviour.

All traffic goes through httpx.MockTransport; nothing reaches the live Space.
"""

import json

import httpx
import pytest

from app.core import finsense


def _sse(request_id: int, result: dict) -> httpx.Response:
    body = f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': request_id, 'result': result})}\n\n"
    return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


def _tool_text(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _client(tool_handler, calls: list | None = None) -> httpx.AsyncClient:
    """Answer initialize/notification, then delegate tools/call to tool_handler."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if calls is not None:
            calls.append((body, dict(request.headers)))
        if body["method"] == "initialize":
            return _sse(body["id"], {"protocolVersion": "2025-03-26", "capabilities": {}})
        if body["method"] == "notifications/initialized":
            return httpx.Response(202)
        return tool_handler(body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(finsense, "_RETRY_BACKOFF_SECONDS", 0)


async def test_analyze_sentiment_parses_python_literal_payload() -> None:
    # Gradio stringifies dicts with str(), not json.dumps().
    text = "{'ok': True, 'label': 'POSITIVE', 'confidence': 0.91, 'sentiment_score': 0.88, 'probabilities': {}, 'model_id': 'm'}"
    calls: list = []
    async with _client(lambda b: _sse(b["id"], _tool_text(text)), calls) as client:
        result = await finsense.analyze_sentiment("Nvidia beats", client=client)

    assert result["ok"] is True
    assert result["label"] == "POSITIVE"
    assert result["sentiment_score"] == 0.88
    tool_call = calls[-1][0]
    assert tool_call["params"]["name"] == "FinSense_Financial_Sentiment_MCP_analyze_sentiment"
    assert tool_call["params"]["arguments"] == {"text": "Nvidia beats"}


async def test_ok_false_surfaces_error_and_no_verdict() -> None:
    text = json.dumps({"ok": False, "error": "model not ready"})
    async with _client(lambda b: _sse(b["id"], _tool_text(text))) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert result == {"ok": False, "error": "model not ready"}


async def test_tool_is_error_surfaces_message() -> None:
    async with _client(lambda b: _sse(b["id"], _tool_text("boom", is_error=True))) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert result["ok"] is False
    assert "boom" in result["error"]
    assert "label" not in result


async def test_malformed_payload_is_not_passed_off_as_a_verdict() -> None:
    text = json.dumps({"label": "BULLISH", "confidence": 0.5, "sentiment_score": 0.1})
    async with _client(lambda b: _sse(b["id"], _tool_text(text))) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert result["ok"] is False
    assert "label" not in result


async def test_retries_once_on_5xx_then_succeeds() -> None:
    attempts = {"n": 0}
    text = json.dumps({"label": "NEUTRAL", "confidence": 0.6, "sentiment_score": 0.0})

    def tool(body: dict) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(503, text="busy")
        return _sse(body["id"], _tool_text(text))

    async with _client(tool) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert attempts["n"] == 2
    assert result["ok"] is True


async def test_gives_up_after_second_5xx() -> None:
    attempts = {"n": 0}

    def tool(body: dict) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(502, text="bad gateway")

    async with _client(tool) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert attempts["n"] == 2
    assert result["ok"] is False
    assert "502" in result["error"]


async def test_401_retries_with_hf_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_TOKEN", "hf_secret")
    text = json.dumps({"label": "NEGATIVE", "confidence": 0.7, "sentiment_score": -0.6})

    def tool(body: dict) -> httpx.Response:
        return _sse(body["id"], _tool_text(text))

    seen: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("authorization"))
        if "authorization" not in request.headers:
            return httpx.Response(401, text="unauthorized")
        body = json.loads(request.content)
        if body["method"] == "initialize":
            return _sse(body["id"], {"protocolVersion": "2025-03-26", "capabilities": {}})
        if body["method"] == "notifications/initialized":
            return httpx.Response(202)
        return tool(body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert result["ok"] is True
    assert seen[0] is None
    assert seen[-1] == "Bearer hf_secret"


async def test_401_without_token_reports_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="unauthorized")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await finsense.analyze_sentiment("x", client=client)

    assert result["ok"] is False
    assert "HF_TOKEN" in result["error"]


async def test_analyze_headlines_joins_with_newlines() -> None:
    text = json.dumps(
        {
            "ok": True,
            "count": 2,
            "overall_label": "NEUTRAL",
            "mean_sentiment_score": 0.0,
            "distribution": {},
            "counts": {},
            "results": [],
            "model_id": "m",
        }
    )
    calls: list = []
    async with _client(lambda b: _sse(b["id"], _tool_text(text)), calls) as client:
        result = await finsense.analyze_headlines(["First one", "", "Second\nline"], client=client)

    assert result["ok"] is True
    assert calls[-1][0]["params"]["arguments"] == {"headlines": "First one\nSecond line"}


async def test_analyze_headlines_rejects_more_than_50() -> None:
    result = await finsense.analyze_headlines([f"h{i}" for i in range(51)])
    assert result["ok"] is False
    assert "50" in result["error"]


async def test_model_status_passes_not_ready_through() -> None:
    text = "{'ready': False, 'status': 'not_ready', 'error': 'no weights', 'repo_files': 1}"
    async with _client(lambda b: _sse(b["id"], _tool_text(text))) as client:
        result = await finsense.model_status(client=client)

    assert result["ready"] is False
    assert result["error"] == "no weights"
