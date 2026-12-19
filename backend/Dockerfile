FROM python:3.12-slim AS dev
RUN pip install --no-cache-dir uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /workspace/backend
# The package source is copied so the editable install resolves; at runtime the repo bind mount
# replaces it, so code edits are picked up by --reload.
COPY pyproject.toml uv.lock ./
COPY anometrics ./anometrics
RUN uv sync --frozen
EXPOSE 8000
CMD ["uvicorn","anometrics.main:create_app","--factory","--host","0.0.0.0","--port","8000","--reload"]
