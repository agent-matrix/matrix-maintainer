FROM node:20-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY apps/frontend/package.json apps/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/frontend .
RUN npm run build

# The runtime needs both Node (Next.js frontend) and Python (FastAPI backend).
# Start from the same Node image the frontend was built with and add Debian's
# Python 3.11, so the copied node_modules run on the Node they were built for.
FROM node:20-bookworm-slim AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv \
    && rm -rf /var/lib/apt/lists/*
# Hugging Face Spaces run the container as uid 1000 (the node image's "node").
WORKDIR /app

# The backend imports matrix_codex (settings, storage, API routes), so the
# package and its dependencies must be installed, not just fastapi/uvicorn.
# uvicorn[standard] brings the websockets library for /ws.
COPY pyproject.toml README.md ./
COPY matrix_codex ./matrix_codex
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir . "uvicorn[standard]"
ENV PATH=/opt/venv/bin:$PATH

COPY apps/backend ./backend
COPY --from=frontend --chown=1000:1000 /app/frontend ./.frontend
COPY deploy/huggingface/start.sh /app/start.sh

# Writable state for the status store; the frontend proxies /status to the
# backend in the same container.
ENV STATE_DIR=/tmp/matrix-codex/state \
    STATUS_SITE_DIR=/tmp/matrix-codex/status-site \
    BACKEND_STATUS_URL=http://127.0.0.1:8000/status \
    NEXT_TELEMETRY_DISABLED=1
RUN mkdir -p /tmp/matrix-codex/state /tmp/matrix-codex/status-site \
    && chmod +x /app/start.sh \
    && chown -R 1000:1000 /tmp/matrix-codex /app
USER 1000

EXPOSE 7860

CMD ["/app/start.sh"]
