import json
import os
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from mcp import Client, MCPError, StdioServerParameters

from app.mcp import MCP_TOOLS, SERVER_NAME, build_server
from app.services.main import create_app

PROTOCOL_VERSIONS = {"auto": "2026-07-28", "legacy": "2025-11-25"}
MODERN = "2026-07-28"


async def _call(name, arguments):
    async with Client(build_server()) as client:
        return await client.call_tool(name, arguments)


def _rpc(method, **params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def _initialize():
    return _rpc(
        "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "test", "version": "1"}
    )


# What a handshake-era client sends on every request.
HEADERS = {"Accept": "application/json, text/event-stream"}


class TestMCPHermesSupport(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        os.environ.pop("HERMES_MCP_TOKEN", None)
        os.environ.pop("MCP_ALLOWED_HOSTS", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_backup)

    async def test_current_and_legacy_clients_can_list_tools(self):
        for mode, version in PROTOCOL_VERSIONS.items():
            async with Client(build_server(), mode=mode) as client:
                self.assertEqual(client.protocol_version, version)
                self.assertEqual(client.server_info.name, SERVER_NAME)
                names = [tool.name for tool in (await client.list_tools()).tools]
            self.assertEqual(names, [tool["name"] for tool in MCP_TOOLS])

    async def test_unknown_tool_is_a_protocol_error(self):
        async with Client(build_server()) as client:
            with self.assertRaises(MCPError) as raised:
                await client.call_tool("no_such_tool", {})
        self.assertEqual(raised.exception.code, -32602)

    async def test_mcp_tools_call_price_and_technicals(self):
        fake_resolver = MagicMock()
        fake_resolver.resolve = AsyncMock(
            return_value={
                "key": "GOLD",
                "display": "GOLD",
                "yf": "GC=F",
                "fh": "OANDA:XAU_USD",
                "confidence": "high",
                "matched_via": "alias",
            }
        )

        with (
            patch("app.mcp.tools.get_ticker_resolver", return_value=fake_resolver),
            patch(
                "app.mcp.tools.yf_core.get_ticker_info",
                return_value={"last_price": 2650.5, "previous_close": 2630.0, "currency": "USD"},
            ),
        ):
            res = await _call("get_market_price", {"query": "gold"})

        self.assertFalse(res.is_error)
        payload = json.loads(res.content[0].text)
        self.assertEqual(payload["resolution"]["yf"], "GC=F")
        self.assertEqual(payload["quote"]["last_price"], 2650.5)

        fake_hist = [
            {"date": f"2026-01-{i + 1:02d}", "open": 100 + i, "high": 102 + i, "low": 99 + i, "price": 100 + i}
            for i in range(25)
        ]
        with (
            patch("app.mcp.tools.get_ticker_resolver", return_value=fake_resolver),
            patch("app.mcp.tools.get_historical_prices", return_value=fake_hist),
        ):
            tech_res = await _call("get_technical_analysis", {"query": "gold", "range": "1M"})

        self.assertFalse(tech_res.is_error)
        tech_payload = json.loads(tech_res.content[0].text)
        self.assertEqual(tech_payload["latest_price"], 124.0)
        self.assertIsNotNone(tech_payload["indicators"]["sma_20"])
        self.assertIsNotNone(tech_payload["indicators"]["rsi_14"])

    async def test_mcp_chart_and_vision_tool(self):
        fake_resolver = MagicMock()
        fake_resolver.resolve = AsyncMock(
            return_value={"key": "GOLD", "display": "GOLD", "yf": "GC=F", "fh": "OANDA:XAU_USD"}
        )
        fake_hist = [
            {"date": f"2026-01-{i + 1:02d}", "open": 100 + i, "high": 102 + i, "low": 99 + i, "price": 100 + i}
            for i in range(25)
        ]

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(b"png-bytes")
            chart_path = tmp.name

        fake_agent = MagicMock()
        fake_agent.generate_chart_image = AsyncMock(return_value=chart_path)
        fake_agent.analyze_chart = AsyncMock(return_value={"direction": "BULLISH", "recommendation": "BUY"})

        fake_intel = MagicMock()
        fake_intel.get_search_signals = AsyncMock(return_value=[{"title": "Gold rallies", "body": "Strong demand"}])

        with (
            patch("app.mcp.tools.get_ticker_resolver", return_value=fake_resolver),
            patch("app.mcp.tools.get_historical_prices", return_value=fake_hist),
            patch("app.mcp.tools.get_vision_agent", return_value=fake_agent),
            patch("app.mcp.tools.get_intelligence_engine", return_value=fake_intel),
        ):
            res = await _call("generate_chart_and_vision", {"query": "gold", "analyze": True})

        self.assertFalse(res.is_error)
        self.assertEqual([block.type for block in res.content], ["text", "image"])
        self.assertEqual(res.content[1].mime_type, "image/png")
        text_payload = json.loads(res.content[0].text)
        self.assertEqual(text_payload["vision_analysis"]["direction"], "BULLISH")
        self.assertFalse(os.path.exists(chart_path))

    async def test_mcp_stdio_process(self):
        server = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp.server"])
        for mode, version in PROTOCOL_VERSIONS.items():
            async with Client(server, mode=mode) as client:
                self.assertEqual(client.protocol_version, version)
                self.assertEqual(len((await client.list_tools()).tools), len(MCP_TOOLS))


class TestMCPOverHTTP(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        os.environ.pop("HERMES_MCP_TOKEN", None)
        os.environ.pop("MCP_ALLOWED_HOSTS", None)
        # Running the lifespan must not start a real bot.
        bot = patch("app.services.main.build_application", return_value=None)
        bot.start()
        self.addCleanup(bot.stop)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_backup)

    def _client(self, host="localhost:8000"):
        client = TestClient(create_app(), base_url=f"http://{host}")
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def test_handshake_client(self):
        client = self._client()
        init = client.post("/mcp", headers=HEADERS, json=_initialize())
        self.assertEqual(init.status_code, 200)
        self.assertEqual(init.json()["result"]["protocolVersion"], "2025-06-18")
        listed = client.post("/mcp", headers=HEADERS, json=_rpc("tools/list"))
        self.assertEqual(len(listed.json()["result"]["tools"]), len(MCP_TOOLS))

    def test_current_client(self):
        meta = {
            "io.modelcontextprotocol/protocolVersion": MODERN,
            "io.modelcontextprotocol/clientCapabilities": {},
        }
        headers = {**HEADERS, "MCP-Protocol-Version": MODERN, "Mcp-Method": "server/discover"}
        response = self._client().post("/mcp", headers=headers, json=_rpc("server/discover", _meta=meta))
        self.assertEqual(response.status_code, 200)
        self.assertIn(MODERN, response.json()["result"]["supportedVersions"])

    def test_discovery_routes(self):
        client = self._client()
        self.assertEqual(client.get("/mcp").json()["tools_count"], len(MCP_TOOLS))
        self.assertEqual(len(client.get("/mcp/tools").json()["tools"]), len(MCP_TOOLS))
        self.assertEqual(client.get("/mcp", headers={"Accept": "text/event-stream"}).status_code, 405)

    def test_foreign_host_and_origin_are_rejected(self):
        rebound = self._client("evil.example").post("/mcp", headers=HEADERS, json=_initialize())
        self.assertEqual(rebound.status_code, 421)
        cross_origin = self._client().post(
            "/mcp", headers={**HEADERS, "Origin": "http://evil.example"}, json=_initialize()
        )
        self.assertEqual(cross_origin.status_code, 403)

    def test_compose_service_name_and_configured_hosts_are_allowed(self):
        os.environ["MCP_ALLOWED_HOSTS"] = "192.168.1.5"
        for host in ("market-tracker:8000", "192.168.1.5:8000", "127.0.0.1:8000"):
            response = self._client(host).post("/mcp", headers=HEADERS, json=_initialize())
            self.assertEqual(response.status_code, 200, host)

    def test_token_guards_the_endpoint_and_allows_any_host(self):
        os.environ["HERMES_MCP_TOKEN"] = "hermes-secret"
        client = self._client("192.168.1.9:8000")
        self.assertEqual(client.post("/mcp", headers=HEADERS, json=_initialize()).status_code, 401)
        headers = {**HEADERS, "Authorization": "Bearer hermes-secret"}
        self.assertEqual(client.post("/mcp", headers=headers, json=_initialize()).status_code, 200)
        headers["Origin"] = "http://evil.example"
        self.assertEqual(client.post("/mcp", headers=headers, json=_initialize()).status_code, 403)


if __name__ == "__main__":
    unittest.main()
