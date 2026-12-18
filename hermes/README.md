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

If exposing over a LAN and you want authentication, set `HERMES_MCP_TOKEN` in `.env` and pass `Authorization: Bearer <token>` in `~/.hermes/config.yaml`.

### Option B: Stdio Transport (Self-contained Subprocess)
If you want Hermes to launch Market Tracker on demand without running the FastAPI server:
```bash
hermes mcp add market_tracker_stdio \
  --command "/home/ironside/Projects/market-tracker-telegrambot/.venv/bin/python" \
  --args "-m" "app.mcp.server"
```
Ensure `PYTHONPATH` points to the repo root (as shown in `hermes/config.example.yaml`).

## 3. Verify Connection
```bash
hermes mcp list
hermes mcp test market_tracker
```
Or inspect the HTTP endpoint directly:
```bash
curl http://localhost:8000/mcp/tools
```
