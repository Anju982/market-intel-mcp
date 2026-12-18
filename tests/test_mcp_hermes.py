import io
import json
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.mcp.protocol import handle_mcp_message
from app.mcp.server import run_stdio_loop
from app.mcp.tools import MCP_TOOLS
from app.services.main import app


class TestMCPHermesSupport(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_backup)

    async def test_mcp_initialize_ping_and_tools_list(self):
        init_res = await handle_mcp_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            }
        )
        self.assertEqual(init_res["id"], 1)
        self.assertEqual(init_res["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init_res["result"]["serverInfo"]["name"], "market-tracker-mcp")
        self.assertIn("tools", init_res["result"]["capabilities"])

        notif_res = await handle_mcp_message({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertIsNone(notif_res)

        ping_res = await handle_mcp_message({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(ping_res["result"], {})

        list_res = await handle_mcp_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        tool_names = [t["name"] for t in list_res["result"]["tools"]]
        self.assertEqual(len(tool_names), len(MCP_TOOLS))
        self.assertIn("get_market_price", tool_names)
        self.assertIn("get_osint_threat_assessment", tool_names)
        self.assertIn("generate_chart_and_vision", tool_names)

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
            res = await handle_mcp_message(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "get_market_price", "arguments": {"query": "gold"}},
                }
            )

        self.assertFalse(res["result"]["isError"])
        payload = json.loads(res["result"]["content"][0]["text"])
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
            tech_res = await handle_mcp_message(
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {"name": "get_technical_analysis", "arguments": {"query": "gold", "range": "1M"}},
                }
            )

        self.assertFalse(tech_res["result"]["isError"])
        tech_payload = json.loads(tech_res["result"]["content"][0]["text"])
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
            res = await handle_mcp_message(
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {"name": "generate_chart_and_vision", "arguments": {"query": "gold", "analyze": True}},
                }
            )

        self.assertFalse(res["result"]["isError"])
        content = res["result"]["content"]
        self.assertEqual(content[0]["type"], "text")
        self.assertEqual(content[1]["type"], "image")
        self.assertEqual(content[1]["mimeType"], "image/png")
        text_payload = json.loads(content[0]["text"])
        self.assertEqual(text_payload["vision_analysis"]["direction"], "BULLISH")
        self.assertFalse(os.path.exists(chart_path))

    async def test_mcp_stdio_loop(self):
        stdin = io.StringIO(
            "\n".join(
                [
                    "{bad json",
                    json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                    json.dumps({"jsonrpc": "2.0", "id": 99, "method": "ping"}),
                    "",
                ]
            )
            + "\n"
        )
        stdout = io.StringIO()
        await run_stdio_loop(stdin=stdin, stdout=stdout)

        lines = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["error"]["code"], -32700)
        self.assertEqual(lines[1]["id"], 99)
        self.assertEqual(lines[1]["result"], {})

    def test_fastapi_http_mcp_endpoints_and_bearer_auth(self):
        client = TestClient(app)

        os.environ.pop("HERMES_MCP_TOKEN", None)
        info = client.get("/mcp")
        self.assertEqual(info.status_code, 200)
        self.assertEqual(info.json()["tools_count"], len(MCP_TOOLS))

        tools_resp = client.get("/mcp/tools")
        self.assertEqual(tools_resp.status_code, 200)
        self.assertEqual(len(tools_resp.json()["tools"]), len(MCP_TOOLS))

        rpc_resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(rpc_resp.status_code, 200)
        self.assertEqual(rpc_resp.json()["result"], {})

        notif_resp = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(notif_resp.status_code, 202)

        # Optional bearer token protection for LAN/remote Hermes Agent
        os.environ["HERMES_MCP_TOKEN"] = "hermes-secret"
        unauth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(unauth.status_code, 401)

        authed = client.post(
            "/mcp",
            headers={"Authorization": "Bearer hermes-secret"},
            json={"jsonrpc": "2.0", "id": 2, "method": "ping"},
        )
        self.assertEqual(authed.status_code, 200)
        self.assertEqual(authed.json()["result"], {})


if __name__ == "__main__":
    unittest.main()
