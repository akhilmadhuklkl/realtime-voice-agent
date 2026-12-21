# Local portfolio demo

## Before the walkthrough

1. Copy `.env.example` to `.env` and set the local database values. Keep the Gemini key backend-only.
2. Start PostgreSQL with `docker compose up -d postgres`.
3. Run `uv --directory backend sync --locked --no-install-project --group dev` and `uv --directory backend run --no-sync python -m alembic upgrade head`.
4. Start the API with `pnpm dev:api` and the browser workspace with `pnpm dev:web`.

## Walkthrough

1. Start a mock session and point out that the app works without a provider key.
2. Ask for appointment availability. Show the available times and the `list_availability` tool activity.
3. Select one time to prepare a proposal. Highlight the pending state and that nothing is booked yet.
4. Confirm the exact proposal. Show the booking reference and the slot leaving availability.
5. Explain that sessions, completed transcript events, proposals, and bookings persist through SQLAlchemy and PostgreSQL. Raw audio is not persisted.
6. Describe the Gemini Live path. The backend mints a short-lived token, while booking tools and confirmation stay server-owned.

## Verification

Run `pnpm test:e2e` for the browser mock booking flow, `pnpm test:api` for backend rules, and `uv --directory backend run --no-sync python -m evaluation.run_mock_eval` for deterministic mock metrics. Deployment is outside this demo.
