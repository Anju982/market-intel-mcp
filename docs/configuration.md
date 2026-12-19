# Configuration

Every setting is read from the environment, loaded from `.env` at startup.
Copy the template and fill it in:

```bash
cp .env.example .env
```

## Required

| Variable | Purpose |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | From [@BotFather](https://t.me/botfather). Without it the API still serves, but the bot does not start. |
| `FinHubAPI` | [finnhub.io](https://finnhub.io/) token for live prices and company news. Note the mixed-case name — it is the literal variable the code reads. |

## AI provider

One of these is needed for `/intel`, `/analyze`, `/vision`, `/chat`,
`/monitor` and LLM ticker fallback. Switch at runtime with `/provider` or
`POST /api/ai/provider`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `AI_PROVIDER` | `ollama` | `ollama` or `gemini`. |
| `OLLAMA_API_KEY` | — | [ollama.com/settings/keys](https://ollama.com/settings/keys). Required when `AI_PROVIDER=ollama`. |
| `OLLAMA_BASE_URL` | `https://ollama.com` | Point at a self-hosted instance if you have one. |
| `OLLAMA_MODEL` | `gpt-oss:120b` | Text generation. |
| `OLLAMA_VISION_MODEL` | `qwen3-vl:235b-cloud` | Chart analysis. |
| `GEMINI_API_KEY` | — | [aistudio.google.com](https://aistudio.google.com/). Required when `AI_PROVIDER=gemini`. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Used for both text and vision. |

## NLP enrichment

| Variable | Purpose |
| --- | --- |
| `HUGGINGFACE_TOKEN` | [Serverless Inference API](https://huggingface.co/settings/tokens) token, used for FinBERT sentiment and zero-shot sector categorization. Without it, news is returned unenriched. |

## Networking

| Variable | Default | Purpose |
| --- | --- | --- |
| `ALLOWED_ORIGINS` | *(unset)* | Comma-separated CORS origins. **Unset yields `[""]`, which blocks every browser origin.** Set it explicitly if a frontend needs access. Avoid `*`, since `allow_credentials=True` is on. |
| `BACKEND_URL` | `http://localhost:8000` | Reserved. Declared for an external consumer; no code reads it. |
| `HERMES_MCP_TOKEN` | *(unset)* | Bearer token for `POST /mcp`. **When unset the auth check is skipped entirely and the MCP endpoint is open.** Set it before exposing port 8000 beyond localhost. |

## OSINT monitor

All optional — each unset key degrades `/monitor` and `/world` rather than
breaking them.

| Variable | Purpose |
| --- | --- |
| `TWITTER_SESSION_COOKIES` | `twikit` session JSON for X/Twitter keyword velocity. |
| `ACLED_API_KEY` | [ACLED](https://acleddata.com/api-data-access/) conflict-event data. |
| `ACLED_EMAIL` | Registered ACLED email; required alongside the key. |
| `GOOGLE_MAPS_API_KEY` | Reserved for Places busyness signals; not read by any code yet. |
| `MARINE_TRAFFIC_API_KEY` | Reserved for AIS vessel data; not read by any code yet. |

## Testing

| Variable | Purpose |
| --- | --- |
| `TICKER_CACHE_DIR` | Overrides the ChromaDB cache location (default `./data/ticker_cache`). `tests/conftest.py` sets this to a temp directory so the suite never touches the live cache. |

## Notes

- `.env` is gitignored and excluded from the Docker build context. Keys never
  belong in the image.
- Docker Compose reads `.env` via `env_file`, so the same file drives both
  local and container runs.
- Nothing in the resolver, the bot, or the API validates keys at startup.
  A missing key surfaces as a degraded response at call time; `start.sh`
  warns about the common ones.
