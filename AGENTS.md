# Project context for AI coding assistants

Architectural context and conventions for agents working on Market Tracker.
Supersedes the former `markdown/gemini.md`.

## What this is

A real-time market backend for commodities, bonds, indices, crypto and
equities. Live data comes from Finnhub and Yahoo Finance. It is consumed
through three surfaces, all served by the same process:

1. **Telegram bot** — the primary interface, ~20 commands.
2. **HTTP API** — FastAPI, including the `/api/hydrate` pipeline that
   assembles historical data, technical indicators, market intelligence and
   multimodal vision analysis in one call.
3. **MCP server** — exposes the same tools to Hermes Agent over streamable
   HTTP (`POST /mcp`) and stdio (`python -m app.mcp.server`).

There is **no frontend in this repository.** Earlier docs described a
Streamlit dashboard on port 8501; no such code exists. `ALLOWED_ORIGINS` and
`BACKEND_URL` are there for an external consumer.

## Layout

```
app/
├── api/          HTTP routers. deps.py holds the shared stores, response
│                 caches, and the symbol-resolution helpers
├── bot/          telegram_bot.py = handlers; application.py = wiring
├── config/       SYMBOL_MAP, CATEGORIES, WS_EXCLUDED_SYMBOLS
├── core/         Market data, analysis, AI providers, osint/ monitors
├── internal/     In-process stores: prices, news, OSINT signals
├── mcp/          tools.py = definitions, protocol.py = SDK server object,
│                 validation.py = argument checks, server.py = stdio
└── services/     main.py: create_app() and the lifespan, nothing else
```

Run with `uvicorn app.services.main:app`, or `./start.sh`.

## Rules

1. **Ticker resolution** goes through `TickerResolver.resolve()`. Never map a
   user-supplied symbol by hand. Inside the API layer, use the helpers in
   `app/api/deps.py` — `resolve_symbol_key`, `friendly_name`,
   `technical_key`, `category_for` — rather than re-deriving the
   `SYMBOL_MAP` lookups.
2. **Routes belong in `app/api/`.** `app/services/main.py` only assembles the
   application. Adding a handler there is the thing this layout prevents.
3. **AI calls go through `get_ai_client()`** (`app/core/ai_provider.py`),
   which abstracts Ollama Cloud and Gemini. Do not import a provider SDK
   directly, and do not hardcode a model name — read it from the client.
4. **NLP enrichment** uses `NLPService` (an Ollama decision model, called
   through `AIClient.decide`). Cap real-time enrichment at the top 3 items to
   stay inside rate limits.
5. **Concurrency:** batch independent external calls into a single
   `asyncio.gather`. Never await I/O in a loop one item at a time.
6. **ChromaDB is synchronous and I/O-bound.** Offload it to the executor and
   keep the L1 `OrderedDict` in front. Both tiers have their own lock —
   see `.jules/bolt.md`, which records this at length.
7. **`PricesStore` must stay thread-safe.** Hold the lock when mutating.
8. **Dependencies** go in `requirements.txt` (runtime) or
   `requirements-dev.txt` (tooling). `pyproject.toml` reads both.
9. **The deployment target is a GCP e2-micro with 1 GB RAM.** No local
   models, no always-on index. That constraint is why NLP is a remote call and
   why the response caches are capped at 20 entries.

## Resolution pipeline

`TickerResolver.resolve()` tries, in order:

1. Normalize input
2. `ALIAS_RULES` ("gold" -> "GOLD") — 189 entries
3. `RESOLVED_TABLE` canonical mappings
4. In-memory L1 cache
5. Literal symbols: exchange-qualified tickers, known crypto, currency pairs
6. Any other single word of up to 10 characters: `yfinance.Search` decides
   whether it is a ticker or a company name. If that finds nothing, the word is
   taken literally with low confidence and not cached
7. ChromaDB vector cache (L2 on disk), for longer or multi-word input
8. `yfinance.Search` discovery for brands and company names
9. LLM fallback via the active provider

Confirmed hits are written back to the cache, so the expensive paths run once
per query.

## Testing

`make test` runs everything except `integration`-marked tests, which need
live credentials. Two autouse fixtures in `tests/conftest.py` keep the suite
hermetic — read the notes there before adding a test that touches the
resolver or an API client.

## Tooling

`make lint` is exactly what CI runs. Style is enforced by ruff; do not
hand-format. `make format` applies fixes.
