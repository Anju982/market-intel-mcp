#!/bin/bash

# Ensure PYTHONPATH includes the current directory for absolute imports
export PYTHONPATH=$PYTHONPATH:$(pwd)

# Start FastAPI backend
echo "Starting FastAPI backend..."
uvicorn app.services.main:app --host 0.0.0.0 --port 8000
