FROM node:20 AS frontend
WORKDIR /app/frontend
COPY apps/frontend/package.json ./package.json
RUN npm install
COPY apps/frontend .
RUN npm run build

FROM python:3.11-slim AS runtime
# Hugging Face Spaces run the container as uid 1000.
RUN useradd -m -u 1000 user
WORKDIR /app

# The backend imports matrix_codex (settings, storage, API routes), so the
# package and its dependencies must be installed, not just fastapi/uvicorn.
COPY pyproject.toml README.md ./
COPY matrix_codex ./matrix_codex
RUN pip install --no-cache-dir . uvicorn

COPY apps/backend ./backend
COPY --from=frontend --chown=user /app/frontend ./.frontend

# Writable state for the status store; the frontend proxies /status to the
# backend in the same container.
ENV STATE_DIR=/tmp/matrix-codex/state \
    STATUS_SITE_DIR=/tmp/matrix-codex/status-site \
    BACKEND_STATUS_URL=http://127.0.0.1:8000/status
RUN mkdir -p /tmp/matrix-codex/state /tmp/matrix-codex/status-site \
    && chown -R user:user /tmp/matrix-codex /app
USER user

EXPOSE 7860

CMD ["bash", "-lc", "uvicorn backend.main:app --host 0.0.0.0 --port 8000 & cd .frontend && npx next start -p 7860"]
