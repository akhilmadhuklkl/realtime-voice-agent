# Backend

FastAPI service for the voice agent. See the root README and [architecture](../ARCHITECTURE.md).

## Local development

Start Postgres from the repository root with `docker compose up -d postgres`, then from this directory run `uv sync --locked --no-install-project --group dev`, `uv run --no-sync python -m alembic upgrade head`, and `uv run --no-sync uvicorn app.main:app --reload --port 8000`.

The health endpoint is `GET /health`. Session lifecycle, transcript events, proposals, and bookings are stored in Postgres. Set `DATABASE_URL` to select another database. Migrations are versioned in `alembic/versions` and should be applied before starting the API.

Run backend checks with `uv run python -m ruff check .` and `uv run python -m pytest -q`. Run the repeatable mock evaluation with `uv run python -m evaluation.run_mock_eval`. The report includes task pass rate, tool accuracy, response completeness, transcript event integrity, and mock-turn response latency. Run `uv run python -m pytest -q evaluation/test_audio_metrics.py` for provider-free WER/CER and fixture checks. The opt-in Gemini Live audio benchmark, its recorded baseline, and limitations are documented in [evaluation/README.md](evaluation/README.md). It is excluded from CI because provider calls consume quota and may incur charges. The PostgreSQL repository smoke test runs when `TEST_DATABASE_URL` is set. CI applies Alembic to a fresh PostgreSQL service and runs that integration check.
