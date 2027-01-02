# Architecture

One Python process serves three surfaces over shared state. `uvicorn` runs
the FastAPI app; the FastAPI lifespan starts the Telegram bot alongside it.

```
                      ┌─────────────────────────────────┐
  Telegram user ────► │  app/bot/telegram_bot.py        │
                      │  ~20 command handlers           │
                      └───────────────┬─────────────────┘
                                      │
  HTTP client   ────► ┌───────────────▼─────────────────┐
                      │  app/api/*  routers             │
  Hermes Agent  ────► │  market · ai · mcp · health     │
   (POST /mcp)        └───────────────┬─────────────────┘
                                      │
  Hermes Agent  ────► ┌───────────────▼─────────────────┐
   (stdio)            │  app/core/*  analysis & AI       │
  app/mcp/server.py   │  app/internal/*  live stores     │
                      └─────────────────────────────────┘
```

## Process assembly

`app/services/main.py` is only a factory. `create_app()` mounts the four
routers and CORS; `lifespan()` builds and starts the Telegram application,
then stops it on shutdown. No route handler lives there.

`app/api/deps.py` constructs `PricesStore` and `NewsStore` once at import.
The routers, the Telegram handlers (via `bot_data`) and the MCP tools all
read those same instances — which is why a price fetched by `/price` in
Telegram is immediately visible to `GET /prices`.

## The three surfaces

**Telegram** is the primary interface. `app/bot/application.py` registers
handlers from the `COMMAND_HANDLERS` map, injects the stores into
`bot_data`, and runs the OSINT flash-alert watchdog on a 10-minute loop.

**HTTP** exposes 15 endpoints. The notable one is `GET /api/hydrate`, which
runs the whole analysis stack for one symbol: historical fetch, then
indicator computation, then intelligence synthesis and chart vision
concurrently via `asyncio.gather`.

**MCP** exposes the same capabilities as 11 tools to Hermes Agent. Both
transports share the server object built in `app/mcp/protocol.py`, so HTTP and
stdio cannot drift. The official MCP SDK handles the protocol, serving both
current and handshake-era clients. HTTP is stateless, checks `Host` and
`Origin`, and requires `HERMES_MCP_TOKEN` when one is set — see
[configuration](configuration.md).

## Data flow for a price query

```
  "/price natural gas"
        │
        ▼
  TickerResolver.resolve()      alias → table → literal symbol →
        │                       yfinance.Search → vector cache → LLM fallback
        ▼
  yfinance / Finnhub            live quote
        │
        ▼
  PricesStore.update()          thread-safe in-memory store
        │
        ▼
  formatted Telegram reply
```

Resolution results from the expensive paths are written back to ChromaDB, so
each novel query pays the cost once. See `AGENTS.md` for the full pipeline.

## Caching

Three tiers, all deliberately small — the deployment target is a GCP e2-micro
with 1 GB of RAM:

| Cache | Where | TTL |
| --- | --- | --- |
| Ticker resolutions L1 | `OrderedDict` in `TickerCache` | LRU, 1000 entries |
| Ticker resolutions L2 | ChromaDB under `./data/ticker_cache` | persistent |
| Historical responses | `app/api/deps.historical_cache` | 60 min |
| Intelligence synthesis | `app/api/deps.intelligence_cache` | 6 h |

ChromaDB calls are synchronous and I/O-bound, so `TickerCache` offloads them
to a 2-worker `ThreadPoolExecutor` and guards the L1 dict and the DB with
separate locks. `.jules/bolt.md` records why at length.

## Background work

Market data is fetched **on demand**, not polled. Earlier revisions ran
WebSocket streaming and a 2-minute Yahoo poller; both were removed to fit the
memory budget, and the remaining code was deleted during the restructure (it
is recoverable from git history).

The one always-on loop is the OSINT flash-alert watchdog in
`app/bot/application.py`.

> **Known gap:** `historical_cache` and `intelligence_cache` are never
> evicted. The TTL is checked on lookup, so stale data is not served, but
> expired entries are only replaced when that exact key is requested again —
> nothing prunes them. Both keyspaces are user-controlled: `historical_cache`
> is keyed partly on the unvalidated `range` query parameter, and
> `intelligence_cache` on any symbol string, since `/api/intelligence` passes
> untracked symbols straight through. `MAX_CACHE_ENTRIES = 20` is the cap the
> removed cleanup task enforced and is currently unused. Reinstating bounded
> eviction is the first follow-up worth doing.
