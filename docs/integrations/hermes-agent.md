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

> **Connecting by another name or IP.** Without a token, the server only accepts
> requests addressed to `localhost`, `127.0.0.1`, `::1` or `market-tracker`
> (the Compose service name), which blocks DNS rebinding from web pages. For a
> LAN IP or hostname, set `HERMES_MCP_TOKEN`, or list it in `MCP_ALLOWED_HOSTS`.
> Anything else gets `421 Invalid Host header`.

### Option B: Stdio Transport (Self-contained Subprocess)
If you want Hermes to launch Market Tracker on demand without running the FastAPI server.

If the project is installed (`pip install -e .`), use the console script — no `PYTHONPATH` needed:
```bash
hermes mcp add market_tracker_stdio --command "market-tracker-mcp"
```

Otherwise invoke the module directly:
```bash
hermes mcp add market_tracker_stdio \
  --command "/path/to/market-intel-mcp/.venv/bin/python" \
  --args "-m" "app.mcp.server"
```
In that case `PYTHONPATH` must point at the repo root, as shown in `hermes/config.example.yaml`.

## Running both as separate Docker Compose projects on the same server

Market Tracker's `docker-compose.yml` and Hermes Agent's are almost
certainly separate compose projects, each with their own default network.
From inside the Hermes container, `localhost` means *that* container, and
Docker's service-name DNS (`market-tracker`) only resolves within the same
project — so neither Option A's URL nor Option B's `--command` work as
written across two Compose stacks without one more step.

**Fix: put both containers on one shared external network.**

```bash
docker network create agent-net
```

This repo's `docker-compose.yml` already joins it:

```yaml
services:
  market-tracker:
    networks:
      - default
      - agent-net
networks:
  agent-net:
    external: true
```

Add the matching block to whatever compose file runs Hermes:

```yaml
services:
  hermes:
    networks:
      - default
      - agent-net
networks:
  agent-net:
    external: true
```

Then register the MCP server using the **Compose service name**, not
`localhost`:

```bash
hermes mcp add market_tracker --url "http://market-tracker:8000/mcp"
```

Traffic now stays entirely on the Docker bridge — it never touches the host
network stack or the public internet. Because of that, `docker-compose.yml`
also binds the published port to `127.0.0.1` only
(`127.0.0.1:8000:8000`), so the API is still reachable from the host itself
(`curl localhost:8000/health`, an SSH tunnel) but not from the public
internet. If you need the port open more broadly for another reason, that's
a separate decision — but it is no longer *required* for Hermes to reach it.

Still set `HERMES_MCP_TOKEN`. Being on a private Docker network narrows who
can reach the endpoint, but any other container you (or something else)
later add to `agent-net` can call it too — the bearer check is the actual
access control, the network is just reducing exposure.

If you'd rather not edit Hermes's compose file, the fallback is
`extra_hosts: ["host.docker.internal:host-gateway"]` on the Hermes service,
then `--url "http://host.docker.internal:8000/mcp"` — but that round-trips
through the host network stack and needs the port actually published there,
which the shared-network approach avoids.

## 3. Verify Connection
```bash
hermes mcp list
hermes mcp test market_tracker
```
Or inspect the HTTP endpoint directly:
```bash
curl http://localhost:8000/mcp/tools
```
