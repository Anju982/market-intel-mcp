#!/usr/bin/env bash
# Start the Market Tracker API and Telegram bot.
# Warns about missing credentials, then hands the process to uvicorn.
set -euo pipefail

cd "$(dirname "$0")"

# Make `app` importable when running from a plain checkout (no pip install).
export PYTHONPATH="${PYTHONPATH:-}:$(pwd)"

warn() { echo "WARNING: $*" >&2; }

# Load .env so the checks below see the same values the app will. The app
# itself loads it via python-dotenv, so a parse failure here must not be
# fatal: warn and carry on rather than blocking startup. Under Docker Compose
# the variables already arrive through env_file and this is a no-op.
if [ -f .env ]; then
    set -a
    # shellcheck disable=SC1091
    . ./.env || warn "Could not parse .env; credential checks below may be wrong."
    set +a
fi

if [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
    warn "TELEGRAM_BOT_TOKEN is not set. The API will serve, but the bot will not start."
fi

if [ -z "${FinHubAPI:-}" ]; then
    warn "FinHubAPI is not set. Live prices and company news will be unavailable."
fi

if [ -z "${HUGGINGFACE_TOKEN:-}" ]; then
    warn "HUGGINGFACE_TOKEN is not set. News will not be sentiment-enriched."
fi

case "$(echo "${AI_PROVIDER:-ollama}" | tr '[:upper:]' '[:lower:]')" in
    ollama)
        if [ -z "${OLLAMA_API_KEY:-}" ]; then
            warn "AI_PROVIDER=ollama but OLLAMA_API_KEY is not set. AI features will be limited."
        fi
        ;;
    gemini)
        if [ -z "${GEMINI_API_KEY:-}" ]; then
            warn "AI_PROVIDER=gemini but GEMINI_API_KEY is not set. AI features will be limited."
        fi
        ;;
    *)
        warn "AI_PROVIDER='${AI_PROVIDER:-}' is not recognised. Expected 'ollama' or 'gemini'."
        ;;
esac

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"

# Prefer the project venv over whatever uvicorn happens to be on PATH, so a
# local run does not silently pick up a different interpreter's packages.
if [ -x .venv/bin/uvicorn ]; then
    UVICORN=.venv/bin/uvicorn
elif command -v uvicorn >/dev/null 2>&1; then
    UVICORN=uvicorn
else
    echo "ERROR: uvicorn not found. Run 'make install', or activate your venv." >&2
    exit 1
fi

echo "Starting Market Tracker on ${HOST}:${PORT}..."
exec "$UVICORN" app.services.main:app --host "$HOST" --port "$PORT"
