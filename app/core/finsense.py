"""Client for the FinSense financial-sentiment MCP server.

FinSense is a public Gradio Space that speaks MCP over streamable HTTP. This
module talks to it with plain JSON-RPC over ``httpx`` (already a runtime
dependency) rather than pulling in an MCP SDK.

Failure is reported, never papered over: every public function returns either
the server's verdict or ``{"ok": False, "error": "..."}`` with no label,
confidence or score in it.
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

FINSENSE_MCP_URL = "https://ironside989-finsense-financial-sentiment-mcp.hf.space/gradio_api/mcp/"

# Gradio prefixes every tool with the Space's name.
_TOOL_PREFIX = "FinSense_Financial_Sentiment_MCP_"
_PROTOCOL_VERSION = "2025-03-26"
_LABELS = frozenset({"POSITIVE", "NEGATIVE", "NEUTRAL"})
MAX_HEADLINES = 50

# Calling model_status loads the model, which the Space says can take up to a
# minute on CPU.
_TIMEOUT = httpx.Timeout(90.0, connect=10.0)
_RETRY_BACKOFF_SECONDS = 1.0


class FinSenseError(Exception):
    """A transport, protocol or tool failure. The message is shown to callers."""


def _failure(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message}


async def _post(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
) -> httpx.Response:
    """POST once, retrying a single time on a 5xx and once with a token on a 401."""
    response = await client.post(url, json=payload, headers=headers)

    if response.status_code >= 500:
        logger.warning("FinSense returned %s, retrying once", response.status_code)
        await asyncio.sleep(_RETRY_BACKOFF_SECONDS)
        response = await client.post(url, json=payload, headers=headers)

    if response.status_code == 401 and "Authorization" not in headers:
        token = os.getenv("HF_TOKEN")
        if not token:
            raise FinSenseError("FinSense returned 401 Unauthorized and HF_TOKEN is not set")
        headers["Authorization"] = f"Bearer {token}"
        response = await client.post(url, json=payload, headers=headers)

    if response.status_code >= 400:
        raise FinSenseError(f"FinSense returned HTTP {response.status_code}: {response.text[:300]}")
    return response


def _rpc_message(response: httpx.Response, request_id: int) -> dict[str, Any]:
    """Extract the JSON-RPC reply from a JSON or SSE (text/event-stream) body."""
    if "text/event-stream" in response.headers.get("content-type", ""):
        candidates = [line[len("data:") :].strip() for line in response.text.splitlines() if line.startswith("data:")]
    else:
        candidates = [response.text]

    for raw in candidates:
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict) and message.get("id") == request_id:
            return message
    raise FinSenseError(f"No JSON-RPC reply with id {request_id} in FinSense response")


def _parse_tool_payload(result: dict[str, Any]) -> dict[str, Any]:
    """Turn a tools/call result into the tool's return dict."""
    content = result.get("content") or []
    text = "\n".join(c.get("text", "") for c in content if c.get("type") == "text").strip()

    if result.get("isError"):
        raise FinSenseError(f"FinSense tool error: {text or 'no message'}")

    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    if not text:
        raise FinSenseError("FinSense tool returned no content")

    # Gradio serialises a returned dict with str(), so the payload is usually a
    # Python literal (single quotes, True/False/None) rather than JSON.
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        try:
            payload = ast.literal_eval(text)
        except (ValueError, SyntaxError) as exc:
            raise FinSenseError(f"Unparseable FinSense tool output: {text[:300]}") from exc

    if not isinstance(payload, dict):
        raise FinSenseError(f"Unexpected FinSense tool output: {text[:300]}")
    return payload


async def call_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    url: str = FINSENSE_MCP_URL,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Run the MCP handshake and call one FinSense tool. Raises FinSenseError."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=_TIMEOUT)
    try:
        init = await _post(
            client,
            url,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": _PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "market-tracker", "version": "1"},
                },
            },
            headers,
        )
        init_reply = _rpc_message(init, 1)
        if "error" in init_reply:
            raise FinSenseError(f"FinSense initialize failed: {init_reply['error']}")
        if session_id := init.headers.get("mcp-session-id"):
            headers["Mcp-Session-Id"] = session_id

        await _post(
            client,
            url,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers,
        )

        response = await _post(
            client,
            url,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": f"{_TOOL_PREFIX}{name}", "arguments": arguments},
            },
            headers,
        )
        reply = _rpc_message(response, 2)
        if "error" in reply:
            error = reply["error"]
            message = error.get("message", error) if isinstance(error, dict) else error
            raise FinSenseError(f"FinSense JSON-RPC error: {message}")
        return _parse_tool_payload(reply.get("result") or {})
    except httpx.HTTPError as exc:
        raise FinSenseError(f"FinSense request failed: {exc!r}") from exc
    finally:
        if owns_client:
            await client.aclose()


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


async def analyze_sentiment(text: str, *, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """Score one headline or short article.

    Returns the server's dict (label, confidence, sentiment_score,
    probabilities, model_id) with ``ok: True``, or ``{"ok": False, "error"}``.
    """
    if not text or not text.strip():
        return _failure("text is empty")
    try:
        payload = await call_tool("analyze_sentiment", {"text": text}, client=client)
    except FinSenseError as exc:
        logger.error("FinSense analyze_sentiment failed: %s", exc)
        return _failure(str(exc))

    if payload.get("ok") is False:
        return _failure(str(payload.get("error") or "FinSense reported failure without a message"))
    if (
        payload.get("label") not in _LABELS
        or not _is_number(payload.get("confidence"))
        or not _is_number(payload.get("sentiment_score"))
    ):
        return _failure(f"Malformed FinSense response: {payload!r}"[:400])
    return {**payload, "ok": True}


async def analyze_headlines(headlines: list[str], *, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """Score up to 50 headlines; they are sent newline-joined, one per line.

    Returns the server's aggregate dict with ``ok: True``, or
    ``{"ok": False, "error"}``.
    """
    # A newline inside a headline would split it in two on the server.
    lines = [" ".join(h.split()) for h in headlines if h and h.strip()]
    if not lines:
        return _failure("no headlines given")
    if len(lines) > MAX_HEADLINES:
        return _failure(f"{len(lines)} headlines given; FinSense accepts at most {MAX_HEADLINES}")
    try:
        payload = await call_tool("analyze_headlines", {"headlines": "\n".join(lines)}, client=client)
    except FinSenseError as exc:
        logger.error("FinSense analyze_headlines failed: %s", exc)
        return _failure(str(exc))

    if payload.get("ok") is False:
        return _failure(str(payload.get("error") or "FinSense reported failure without a message"))
    if (
        payload.get("overall_label") not in _LABELS
        or not _is_number(payload.get("mean_sentiment_score"))
        or not isinstance(payload.get("results"), list)
    ):
        return _failure(f"Malformed FinSense response: {payload!r}"[:400])
    return {**payload, "ok": True}


async def model_status(*, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """Return the server's readiness dict, or ``{"ok": False, "ready": False, "error"}``."""
    try:
        payload = await call_tool("model_status", {}, client=client)
    except FinSenseError as exc:
        return {**_failure(str(exc)), "ready": False}
    return payload
