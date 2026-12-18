# syntax=docker/dockerfile:1

# The Playwright image ships the system libraries headless Chrome needs.
# Kaleido 1.x no longer bundles Chromium, so chart rendering depends on them;
# see docs/guides/kaleido-chrome-fix.md.
FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_HOME=/home/appuser

WORKDIR /app

# Dependencies first, so edits to application code do not invalidate this layer.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

# Run as a non-root user. Chrome is fetched *as that user* so it lands in a
# HOME the runtime user can actually read.
RUN useradd --create-home --home-dir "$APP_HOME" --shell /bin/bash appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser
ENV HOME=$APP_HOME

RUN yes | plotly_get_chrome

COPY --chown=appuser:appuser . .

EXPOSE 8000

# start.sh warns about missing credentials, then execs uvicorn.
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["./start.sh"]
