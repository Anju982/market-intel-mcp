"""Tool argument validation, and chart rendering off the event loop."""

import asyncio
import os
import threading
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import plotly.graph_objects as go
import pytest

from app.core.vision_agent import VisionAgent
from app.mcp.tools import MCP_TOOLS, call_mcp_tool
from app.mcp.validation import validate_arguments

SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in MCP_TOOLS}


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        ("generate_chart_and_vision", {"query": "gold", "analyze": "false"}, {"query": "gold", "analyze": False}),
        ("get_market_news", {"limit": "5"}, {"limit": 5}),
        ("get_market_news", {"limit": 5.0, "query": None}, {"limit": 5}),
        ("get_technical_analysis", {"query": "gold", "range": "1y"}, {"query": "gold", "range": "1Y"}),
        (
            "generate_chart_and_vision",
            {"query": "gold", "indicators": ["sma 20"]},
            {"query": "gold", "indicators": ["SMA 20"]},
        ),
        ("resolve_ticker", {"query": "gold", "unexpected": 1}, {"query": "gold"}),
        ("get_ai_provider_status", None, {}),
    ],
)
def test_valid_arguments_are_converted(tool, arguments, expected):
    assert validate_arguments(SCHEMAS[tool], arguments) == expected


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("get_market_price", {}, "Missing required 'query'"),
        ("get_market_price", {"query": 42}, "must be a string"),
        ("get_market_price", ["gold"], "must be an object"),
        ("generate_chart_and_vision", {"query": "gold", "analyze": "no"}, "true or false"),
        ("generate_chart_and_vision", {"query": "gold", "range": "5Y"}, "one of: 1M, 3M, 6M, 1Y"),
        ("generate_chart_and_vision", {"query": "gold", "indicators": ["MACD"]}, "one of: SMA 20"),
        ("generate_chart_and_vision", {"query": "gold", "indicators": "SMA 20"}, "must be a list"),
        ("get_market_news", {"limit": -1}, "between 1 and 50"),
        ("get_top_movers", {"limit": 500}, "between 1 and 50"),
        ("get_top_movers", {"limit": True}, "whole number"),
        ("get_top_movers", {"screener_type": "winners"}, "one of: gainers"),
    ],
)
@pytest.mark.asyncio
async def test_invalid_arguments_are_reported_without_running_the_tool(tool, arguments, message):
    with (
        patch("app.mcp.tools.get_ticker_resolver") as resolver,
        patch("app.mcp.tools.yf_core.get_top_movers") as movers,
    ):
        content, is_error = await call_mcp_tool(tool, arguments)
    assert is_error
    assert message in content[0]["text"]
    resolver.assert_not_called()
    movers.assert_not_called()


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {"date": pd.date_range("2026-01-01", periods=3), "open": 1.0, "high": 2.0, "low": 1.0, "price": 1.5}
    )


@pytest.mark.asyncio
async def test_rendering_leaves_the_loop_free_and_runs_one_at_a_time():
    lock = threading.Lock()
    running, peak, ticks = 0, 0, 0

    def slow_render(_figure, _path):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.2)
        with lock:
            running -= 1

    async def heartbeat():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    agent = VisionAgent(ai_client=MagicMock())
    beat = asyncio.create_task(heartbeat())
    with patch.object(go.Figure, "write_image", slow_render):
        paths = await asyncio.gather(*(agent.generate_chart_image("GOLD", _frame(), []) for _ in range(3)))
    beat.cancel()
    for path in paths:
        os.remove(path)

    assert peak == 1
    assert ticks > 10


@pytest.mark.asyncio
async def test_failed_render_removes_its_temp_file(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    agent = VisionAgent(ai_client=MagicMock())
    agent.analyze_chart = AsyncMock()
    with patch.object(go.Figure, "write_image", side_effect=RuntimeError("no chrome")), pytest.raises(RuntimeError):
        await agent.generate_chart_image("GOLD", _frame(), [])
    assert list(tmp_path.iterdir()) == []
