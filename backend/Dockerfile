# syntax=docker/dockerfile:1

# ---- dev: used by docker compose (hot reload, dev dependencies) ----
FROM python:3.12-slim AS dev
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /workspace/backend
# The package source is copied so the editable install resolves; at runtime the repo bind mount
# replaces it, so code edits are picked up by --reload.
COPY pyproject.toml uv.lock ./
COPY anometrics ./anometrics
RUN uv sync --frozen
EXPOSE 8000
CMD ["uvicorn","anometrics.main:create_app","--factory","--host","0.0.0.0","--port","8000","--reload"]

# ---- builder: production dependencies only, into /opt/venv ----
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /build
COPY pyproject.toml uv.lock ./
COPY anometrics ./anometrics
RUN uv sync --frozen --no-dev --no-editable

# ---- runtime: what Cloud Run runs (API, and jobs through a command override) ----
FROM python:3.12-slim AS runtime
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app
COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /home/app
USER 10001
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn anometrics.main:create_app --factory --host 0.0.0.0 --port ${PORT}"]
