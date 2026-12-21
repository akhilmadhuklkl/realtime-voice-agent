# Backend

FastAPI service foundation. See the root README and [architecture](../ARCHITECTURE.md).

## Local development

From this directory, run `uv sync --group dev` and then `uv run uvicorn app.main:app --reload --port 8000`.

The health endpoint is `GET /health`. Application routes and persistence are introduced in later project tasks.
