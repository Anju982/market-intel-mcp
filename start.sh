#!/bin/bash

# Ensure PYTHONPATH includes the current directory
export PYTHONPATH=$PYTHONPATH:$(pwd)

# Basic environment check
if [ -z "$TELEGRAM_BOT_TOKEN" ]; then
    echo "WARNING: TELEGRAM_BOT_TOKEN is not set. Bot will not start."
fi

if [ -z "$GEMINI_API_KEY" ]; then
    echo "WARNING: GEMINI_API_KEY is not set. AI features will be limited."
fi

# Start FastAPI backend
echo "Starting FastAPI backend..."
exec uvicorn app.services.main:app --host 0.0.0.0 --port 8000
