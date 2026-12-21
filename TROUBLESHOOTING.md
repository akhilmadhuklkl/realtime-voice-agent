# Troubleshooting

This guide covers the local development setup. Deployment and production operations are outside the current project scope.

## PostgreSQL does not start or the API cannot connect

- Check Docker Desktop is running, then inspect the service with `docker compose ps` and `docker compose logs postgres`.
- The default database listens on port `5432`. If another local PostgreSQL service owns that port, stop it or update the Compose port mapping and `DATABASE_URL` together.
- Start the service with `docker compose up -d postgres` and apply migrations from the repository root with `uv --directory backend run --no-sync python -m alembic upgrade head`.
- If local database credentials were changed after the Compose volume was created, PostgreSQL keeps the old credentials in the existing volume. Either restore the values that initialized the volume or intentionally recreate the local database volume. Recreating it deletes local database data.

## Frontend cannot reach the API

- Start the API and web app in separate terminals with `pnpm dev:api` and `pnpm dev:web`.
- The API uses port `8000` and the web app uses port `3000` by default. Check for another process using either port.
- CORS is configured for `http://localhost:3000` and `http://127.0.0.1:3000`. Use one of those exact origins during local development.
- Open `http://localhost:8000/health` to check the API process. This does not verify the database migration or Gemini provider configuration.

## Realtime voice does not connect

- Mock mode works without a Gemini API key. Use it to distinguish application and database setup issues from provider issues.
- Live mode requires `GEMINI_API_KEY` in the repository-root `.env` file. Restart the API after changing `.env` so the process reloads settings.
- Keep the key in the backend environment. Do not prefix it with `NEXT_PUBLIC_`, paste it into browser code, or include it in logs or screenshots.
- Google AI Studio eligibility, model access, quota, and network availability affect Gemini Live sessions. A `provider_not_configured` response indicates the API process did not load a key. A sanitized provider failure may require checking model eligibility or quota in the provider console.
- Microphone access is required for browser voice input. Allow the permission prompt for the local app origin, and check the browser’s site permission settings if the prompt was dismissed earlier.

## E2E browser test cannot start

- Install frontend dependencies with `pnpm install` and backend dependencies with `uv --cache-dir backend/.uv-cache --directory backend sync --locked --no-install-project --group dev`.
- Install Playwright Chromium with `pnpm --dir frontend exec playwright install chromium` when running outside the configured Windows Chrome path.
- The E2E test starts its own API and Next.js servers and uses a disposable SQLite database. Close other processes using the configured test ports if startup fails.
- If the default test ports are occupied, set `E2E_API_PORT` and `E2E_WEB_PORT` to available local ports before running `pnpm test:e2e`.

## Evaluation commands

- Run deterministic checks without provider calls using `uv --directory backend run --no-sync python -m evaluation.run_mock_eval`.
- Run WER/CER and WAV fixture checks without a provider key using `uv --directory backend run --no-sync python -m pytest -q evaluation/test_audio_metrics.py`.
- The Gemini Live audio benchmark is opt-in, sends synthetic clips to the configured provider, consumes quota, and may incur charges. Follow the acknowledgement command and interpretation notes in [backend/evaluation/README.md](backend/evaluation/README.md).
