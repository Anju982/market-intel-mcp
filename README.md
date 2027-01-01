# Market Tracker

[![CI](https://github.com/Anju982/market-intel-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Anju982/market-intel-mcp/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

Real-time market tracking for commodities, bonds, indices, crypto and
equities — with AI-enriched news, technical analysis, chart vision and
geopolitical OSINT, delivered over Telegram, HTTP and MCP.

Built to run 24/7 on a **GCP e2-micro free tier instance** (1 GB RAM), which
is why NLP is a remote call, data is fetched on demand, and caches are small.

## Three surfaces, one process

| Surface | Entry point | What it's for |
| --- | --- | --- |
| **Telegram bot** | `/price`, `/intel`, `/vision`, … | The primary interface — 20 commands |
| **HTTP API** | `http://localhost:8000/docs` | 15 endpoints, including the `/api/hydrate` analysis pipeline |
| **MCP server** | `POST /mcp`, `python -m app.mcp.server` | 11 tools for [Hermes Agent](docs/integrations/hermes-agent.md) |

> There is no frontend in this repo. `ALLOWED_ORIGINS` and `BACKEND_URL`
> exist for an external consumer.

## Features

- **Natural-language ticker resolution** — `/price natural gas` or
  `saudi aramco` resolve through a seven-stage pipeline: 189 alias rules, a
  canonical table, a ChromaDB vector cache, regex derivation, `yfinance`
  search discovery, then an LLM fallback. Results from the expensive stages
  are cached, so each novel query costs once.
- **Selectable AI provider** — Ollama Cloud (default) or Google Gemini,
  switchable at runtime with `/provider` without a restart.
- **News sentiment** — an Ollama Cloud decision model labels each headline's
  sentiment and sector, so no model is ever loaded locally. Needs an Ollama key
  with a paid plan or usage credits, even if Gemini writes the reports.
- **Multimodal chart analysis** — renders a candlestick chart and reasons
  over it for support, resistance and a recommendation.
- **Geopolitical OSINT** — composite threat scoring from GDELT conflict
  events, ACLED fatalities and X/Twitter keyword velocity, with a flash-alert
  watchdog.

## Quick start

```bash
git clone https://github.com/Anju982/market-intel-mcp.git
cd market-intel-mcp
make install
make configure            # interactive wizard — hidden input, no plaintext typing in a template
./start.sh
```

You need `TELEGRAM_BOT_TOKEN` and `FinHubAPI` at minimum, plus one AI
provider key. [`docs/configuration.md`](docs/configuration.md) lists every
variable, what degrades without it, and how `make configure`/`make configure-check`
work. Prefer editing the file by hand? `cp .env.example .env` still works.

### Docker

```bash
make configure             # or: cp .env.example .env
docker compose up --build -d
```

API docs land at `http://localhost:8000/docs`. See the
[deployment guide](docs/guides/docker-deployment.md) for GCP instructions.

## Bot commands

| Command | Description |
| --- | --- |
| `/price <asset>` | Real-time price and summary |
| `/news <asset>` | 15 latest articles with AI sentiment and sector tags |
| `/mood <asset>` | Vibe check: aggregated news plus technical sentiment |
| `/intel <asset>` | AI market intelligence synthesis |
| `/analyze <asset>` | Detailed technical and fundamental analysis |
| `/vision <asset>` | Multimodal AI analysis of the technical chart |
| `/chart <asset>` | High-resolution technical chart |
| `/chat <query>` | Interactive chat with the market analyst |
| `/sentiment <asset>` | Analyst ratings and AI news sentiment |
| `/dividends <asset>` | Dividend history and yield |
| `/movers` | Top gainers and losers |
| `/calendar` | Upcoming economic events |
| `/monitor` | Geopolitical OSINT threat assessment |
| `/world` | Full situational-awareness digest |
| `/resolve <name>` | Inspect the ticker resolution pipeline |
| `/aliases` | List known market aliases |
| `/provider` | View or switch the active AI provider |

## Project layout

```
app/
├── api/          HTTP routers; deps.py holds shared stores and symbol helpers
├── bot/          telegram_bot.py = handlers, application.py = wiring
├── config/       Symbol maps and categories
├── core/         Market data, analysis, AI providers, osint/ monitors
├── internal/     In-process stores for prices, news and OSINT signals
├── mcp/          Tool definitions, SDK server, stdio transport
└── services/     main.py: create_app() and the lifespan
docs/             Guides, integrations, configuration, design history
hermes/           Hermes Agent skill and config template
scripts/          Cache admin and environment verification
tests/            pytest suite
```

Architecture, data flow and caching are documented in
[`docs/architecture.md`](docs/architecture.md).

## Development

```bash
make dev      # deps + pre-commit hooks + blame config
make test     # suite, skipping tests that need live credentials
make lint     # exactly what CI runs
make format   # apply ruff fixes
```

`make help` lists everything. See [CONTRIBUTING.md](CONTRIBUTING.md) for
conventions, and [AGENTS.md](AGENTS.md) if you are pointing an AI assistant
at this repo.

## Tech stack

**Backend** FastAPI · uvicorn · `websockets` · yfinance · pandas
**Bot** python-telegram-bot
**AI** Ollama Cloud (`gpt-oss:120b`, `qwen3-vl:235b-cloud`) or Gemini
(`gemini-2.5-flash`) · Ollama Cloud `clef-2` for news sentiment
**Storage** ChromaDB vector cache · in-memory stores
**Charts** Plotly · Kaleido
**Infra** Docker · GCP e2-micro

## Troubleshooting

**`Chart error: Kaleido requires Google Chrome to be installed`** — Kaleido
1.0+ no longer bundles Chromium. The `Dockerfile` already handles this;
rebuild with `docker compose up --build -d`. For a bare VM, follow
[`docs/guides/kaleido-chrome-fix.md`](docs/guides/kaleido-chrome-fix.md) and
verify with `python scripts/verify_kaleido.py`.

**Bot does not respond** — `TELEGRAM_BOT_TOKEN` is unset or invalid. The API
still serves; the logs say `TELEGRAM_BOT_TOKEN not found!`.

**AI commands return "Offline"** — the active provider's key is missing.
Check `GET /health` for the resolved provider and model.

## License

[MIT](LICENSE)
