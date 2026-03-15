#!/bin/bash

# Start FastAPI backend
echo "Starting FastAPI backend..."
uvicorn main:app --host 0.0.0.0 --port 8000

# Wait for background processes
# (Removing streamlit and allowing uvicorn to run in foreground or keeping wait if backgrounded)
# Let's run uvicorn in foreground now since it's the only main process
# Alternatively, keep it backgrounded if we want to add more later.
# For now, let's keep it simple:
