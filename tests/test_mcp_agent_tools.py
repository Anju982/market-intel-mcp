"""Tool definitions, result shapes, time limits, comparison and sentiment fallback."""

import asyncio
import json
import threading
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import plotly.graph_objects as go
import pytest
from mcp import Client

from app.core.synergy_provider import SynergyDataProvider
from app.core.vision_agent import VisionAgent
from app.mcp import MCP_TOOLS, build_server, call_mcp_tool
from app.mcp import tools as mcp_tools

HISTORY = [{"date": f"2026-01-{d:02d}", "open": d, "high": d + 1, "low": d, "price": float(d)} for d in range(1, 26)]
QUOTE = {"last_price": 30.0, "previous_close": 29.0, "change_pct": 3.4, "currency": "USD"}
SCREENER = [{"symbol": "ABC", "shortName": "Abc", "regularMarketPrice": 2.0, "irrelevant": "x" * 500}]


def _resolver() -> MagicMock:
    async def resolve(query: str) -> dict:
        if query == "nothing":
            return {"key": None}
        symbol = query.upper()
        return {"key": symbol, "display": symbol, "yf": symbol, "fh": symbol, "confidence": "high", "matched_via": "x"}

    resolver = MagicMock()
    resolver.resolve = AsyncMock(side_effect=resolve)
    return resolver


@pytest.fixture
def offline_services(tmp_path):
    """Stand-ins for everything a tool reaches outside the process."""
    synergy = MagicMock()
    synergy.get_synergy_data = AsyncMock(
        return_value={"articles": [{"title": "t"}], "consensus_score": None, "technical": {}, "warning": "w"}
    )
    intel = MagicMock()
    intel.ai_client.provider = "ollama"
    intel.ai_client.active_model = "model"
    intel.synthesize_market_view = AsyncMock(return_value="report")
    intel.synthesize_geopolitical_threat = AsyncMock(return_value="brief")
    intel.get_search_signals = AsyncMock(return_value=[])
    manager = MagicMock()
    manager.get_latest_monitor_data = AsyncMock(
        return_value={"threat_level": "Unknown", "threat_score": None, "sources": {}, "signals": []}
    )
    chart = tmp_path / "chart.png"
    chart.write_bytes(b"png")
    agent = MagicMock()
    agent.generate_chart_image = AsyncMock(return_value=str(chart))
    agent.analyze_chart = AsyncMock(return_value={"direction": "NEUTRAL"})

    with (
        patch("app.mcp.tools.get_ticker_resolver", return_value=_resolver()),
        patch("app.mcp.tools.get_historical_prices", return_value=HISTORY),
        patch("app.mcp.tools.yf_core.get_ticker_info", return_value=dict(QUOTE)),
        patch("app.mcp.tools.yf_core.get_top_movers", return_value=SCREENER),
        patch("app.core.synergy_provider.get_synergy_provider", return_value=synergy),
        patch("app.mcp.tools.get_intelligence_engine", return_value=intel),
        patch("app.core.osint.monitor_manager.MonitorManager", return_value=manager),
        patch("app.mcp.tools.get_vision_agent", return_value=agent),
    ):
        yield


ARGUMENTS = {
    "resolve_ticker": {"query": "gold"},
    "get_market_price": {"query": "gold"},
    "get_market_news": {},
    "get_market_mood": {"query": "gold"},
    "get_technical_analysis": {"query": "gold"},
    "get_market_intelligence": {"query": "gold"},
    "get_osint_threat_assessment": {},
    "generate_chart_and_vision": {"query": "gold"},
    "get_top_movers": {},
    "compare_assets": {"queries": ["gold", "silver"]},
    "get_ai_provider_status": {},
}


@pytest.mark.parametrize("name", [tool["name"] for tool in MCP_TOOLS])
@pytest.mark.asyncio
async def test_every_result_matches_its_output_schema(name, offline_services):
    # The SDK client rejects structured content that does not fit the schema.
    async with Client(build_server(news_store=MagicMock())) as client:
        await client.list_tools()
        result = await client.call_tool(name, ARGUMENTS[name])
    assert not result.is_error, result.content[0].text
    assert result.structured_content == json.loads(result.content[0].text)


def test_every_tool_is_marked_read_only():
    for tool in MCP_TOOLS:
        assert tool["title"]
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["destructiveHint"] is False


@pytest.mark.asyncio
async def test_top_movers_are_compact(offline_services):
    content, _ = await call_mcp_tool("get_top_movers", {})
    (quote,) = json.loads(content[0]["text"])["quotes"]
    assert (quote["symbol"], quote["name"], quote["price"]) == ("ABC", "Abc", 2.0)
    assert "irrelevant" not in quote


@pytest.mark.asyncio
async def test_compare_assets_reports_failures_per_row(offline_services):
    content, is_error = await call_mcp_tool("compare_assets", {"queries": ["gold", "nothing"]})
    good, bad = json.loads(content[0]["text"])["assets"]
    assert not is_error
    assert (good["price"], good["day_change_pct"], good["above_sma_20"]) == (30.0, 3.4, True)
    assert good["period_change_pct"] == 2400.0
    assert "Could not resolve" in bad["error"]

    _, all_failed = await call_mcp_tool("compare_assets", {"queries": ["nothing", "nothing"]})
    assert all_failed


@pytest.mark.parametrize("queries", [["gold"], ["a", "b", "c", "d", "e", "f"]])
@pytest.mark.asyncio
async def test_compare_assets_limits_the_number_of_assets(queries):
    content, is_error = await call_mcp_tool("compare_assets", {"queries": queries})
    assert is_error
    assert "between 2 and 5" in content[0]["text"]


@pytest.mark.asyncio
async def test_slow_tool_is_cut_off(monkeypatch):
    async def never_returns(*_args):
        await asyncio.sleep(60)

    monkeypatch.setattr(mcp_tools, "_run_tool", never_returns)
    monkeypatch.setattr(mcp_tools, "DEFAULT_TIMEOUT_SECONDS", 0.05)
    content, is_error = await call_mcp_tool("resolve_ticker", {"query": "gold"})
    assert is_error
    assert "did not finish in time" in content[0]["text"]


@pytest.mark.asyncio
async def test_nan_is_sent_as_null(offline_services):
    with patch("app.mcp.tools.yf_core.get_ticker_info", return_value={"last_price": 1.0, "market_cap": float("nan")}):
        content, _ = await call_mcp_tool("get_market_price", {"query": "gold"})
    assert "NaN" not in content[0]["text"]
    assert json.loads(content[0]["text"])["quote"]["market_cap"] is None


@pytest.mark.asyncio
async def test_cancelled_render_removes_its_file_once_written(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    started, release = threading.Event(), threading.Event()

    def slow_render(_figure, path):
        started.set()
        release.wait(5)
        with open(path, "wb") as image:
            image.write(b"png")

    frame = pd.DataFrame(HISTORY)
    agent = VisionAgent(ai_client=MagicMock())
    with patch.object(go.Figure, "write_image", slow_render):
        task = asyncio.create_task(agent.generate_chart_image("GOLD", frame, []))
        await asyncio.to_thread(started.wait, 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        release.set()
        for _ in range(100):
            if not list(tmp_path.iterdir()):
                break
            await asyncio.sleep(0.02)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [({"ok": True, "mean_sentiment_score": -0.4}, -0.4), ({"ok": False, "error": "paused"}, None)],
)
@pytest.mark.asyncio
async def test_finsense_scores_headlines_when_hugging_face_cannot(verdict, expected):
    provider = SynergyDataProvider()
    provider.api_key = None
    provider.nlp.get_sentiment = AsyncMock(return_value={"label": "error", "score": 0.0})
    provider.nlp.categorize_news = AsyncMock(return_value="General")
    fallback = AsyncMock(return_value=verdict)
    with (
        patch("app.core.synergy_provider.analyze_headlines", fallback),
        patch("app.core.synergy_provider.yf_core.get_ticker_news", return_value=[{"title": "a"}, {"title": "b"}]),
        patch("app.core.synergy_provider.get_historical_prices", return_value=[]),
    ):
        data = await provider.get_synergy_data(symbol="AAPL")
    fallback.assert_awaited_once_with(["a", "b"])
    assert data["consensus_score"] == expected
    assert ("FinSense" in data["warning"]) is (expected is not None)
