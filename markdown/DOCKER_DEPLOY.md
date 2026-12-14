# Docker Deployment Guide - Commodity Price Tracker

This guide provides step-by-step instructions to deploy the Commodity Price Tracker using Docker.

## 📋 Prerequisites
- **Docker**: [Install Docker](https://docs.docker.com/get-docker/)
- **Docker Compose**: [Install Docker Compose](https://docs.docker.com/compose/install/)

## 🚀 Deployment Steps

### 1. Environment Configuration
First, create your local environment file by copying the template:
```bash
cp .env.example .env
```
Open `.env` and fill in your API keys:
- `AI_PROVIDER`: `ollama` (default) or `gemini`.
- `OLLAMA_API_KEY`: Your Ollama Cloud API key (from https://ollama.com/settings/keys).
- `GEMINI_API_KEY`: Optional Google Gemini API key (if selecting `gemini`).
- `HUGGINGFACE_TOKEN`: Your Hugging Face token.
- `FinHubAPI`: Your Finnhub token.
- `TELEGRAM_BOT_TOKEN`: Your Telegram bot token from @BotFather.

### 2. Build and Start
Run the following command to build the image and start the container in detached mode:
```bash
docker-compose up --build -d
```

### 3. Verify the Deployment
- **Backend API**: Check the health endpoint:
  ```bash
  curl http://localhost:8000/health
  ```
- **Telegram Bot**: Send `/start` to your bot in Telegram to verify it's responsive.

## 🛠️ Maintenance & Troubleshooting

### Viewing Logs
To see real-time logs from the container:
```bash
docker-compose logs -f
```

### Stopping the App
To stop and remove the containers:
```bash
docker-compose down
```

### Data Persistence
The Ticker Resolution cache (ChromaDB) is stored in the `./data` directory on your host machine. This ensures that the cache is preserved even if you rebuild or restart the container.

### Resetting the Cache
If you need to clear the ticker cache, you can delete the contents of the local `./data/ticker_cache` folder or use the `scripts/cache_admin.py` inside the container:
```bash
docker-compose exec commodity-tracker python scripts/cache_admin.py stats
```

## 🔄 Updating & Rebuilding

When you make changes to the source code, you need to rebuild the Docker image for the changes to take effect:

1. **Rebuild & Restart**:
   ```bash
   docker-compose up --build -d
   ```
   *Note: Using the `--build` flag ensures that Docker picks up any changes in your code or `requirements.txt`.*

2. **Clean Up Old Images** (Optional):
   If you rebuild frequently, you may want to remove unused images to save disk space:
   ```bash
   docker image prune -f
   ```
