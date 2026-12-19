# Hermes Agent Integration Guide

Market Tracker can run as an **MCP (Model Context Protocol) supporter** for [Hermes Agent](https://github.com/NousResearch/hermes-agent), exposing live prices, AI-enriched news, technical indicators, candlestick chart vision analysis, and geopolitical OSINT threat intelligence as native Hermes tools.

## 1. Install the Hermes Skill
Copy the skill into your Hermes skills directory:
```bash
mkdir -p ~/.hermes/skills/market-tracker
cp hermes/SKILL.md ~/.hermes/skills/market-tracker/SKILL.md
```

## 2. Connect the MCP Server to Hermes

### Option A: HTTP Transport (Recommended on Local / LAN)
When Market Tracker is running (`./start.sh`), it serves MCP at `http://localhost:8000/mcp` (or `http://<LAN-IP>:8000/mcp`).

Add via Hermes CLI:
```bash
hermes mcp add market_tracker --url "http://localhost:8000/mcp"
```
Or paste Option A from `hermes/config.example.yaml` into `~/.hermes/config.yaml`.

> **The endpoint is unauthenticated unless you set a token.** When
> `HERMES_MCP_TOKEN` is unset the bearer check is skipped entirely, so
> anything that can reach port 8000 can call every market and OSINT tool.
> Set it in `.env` and pass `Authorization: Bearer <token>` in
> `~/.hermes/config.yaml` before binding beyond localhost.

### Option B: Stdio Transport (Self-contained Subprocess)
If you want Hermes to launch Market Tracker on demand without running the FastAPI server.

If the project is installed (`pip install -e .`), use the console script — no `PYTHONPATH` needed:
```bash
hermes mcp add market_tracker_stdio --command "market-tracker-mcp"
```

Otherwise invoke the module directly:
```bash
hermes mcp add market_tracker_stdio \
  --command "/path/to/market-tracker-telegrambot/.venv/bin/python" \
  --args "-m" "app.mcp.server"
```
In that case `PYTHONPATH` must point at the repo root, as shown in `hermes/config.example.yaml`.

## 3. Verify Connection
```bash
hermes mcp list
hermes mcp test market_tracker
```
Or inspect the HTTP endpoint directly:
```bash
curl http://localhost:8000/mcp/tools
```
