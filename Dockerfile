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

# Run as a non-root user, pinned to uid 1000 so the bind-mounted ./data stays
# writable for the typical host user. The base image already owns uid 1000 as
# `pwuser`, so remove it first — only its system libraries are used here, not
# Playwright itself. Chrome is fetched *as* the runtime user below, so it lands
# in a HOME that user can read; fetching it as root would leave kaleido unable
# to find it.
RUN userdel --remove pwuser 2>/dev/null || true; \
    useradd --create-home --home-dir "$APP_HOME" --uid 1000 --shell /bin/bash appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app "$APP_HOME"

USER appuser
ENV HOME=$APP_HOME

RUN yes | plotly_get_chrome

COPY --chown=appuser:appuser . .

# Prove chart rendering actually works *as the runtime user* before shipping
# the image. Kaleido resolves Chrome through $HOME, so a mismatch between the
# user that fetched it and the user that runs would otherwise only surface as
# a failed /chart at runtime. Fail the build here instead.
RUN python scripts/verify_kaleido.py

EXPOSE 8000

# start.sh warns about missing credentials, then execs uvicorn.
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["./start.sh"]
