# Local portfolio demo

## Before the walkthrough

1. Copy `.env.example` to `.env`. The example values work for the local Compose database. Leave `GEMINI_API_KEY` blank for mock mode. For live mode, add a Gemini key only to this backend-read `.env` file.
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
7. If a provider key is configured, optionally start a realtime session and show live microphone input, transcript events, interruption, and speech playback. Keep the mock walkthrough as the reliable offline path.

## Verification

Run `pnpm lint:api`, `pnpm test:api`, `pnpm lint:web`, `pnpm typecheck:web`, `pnpm build`, and `pnpm test:e2e` for the local checks. Run `uv --directory backend run --no-sync python -m evaluation.run_mock_eval` for deterministic mock metrics. The quota-consuming labeled audio benchmark is documented separately in [backend/evaluation/README.md](backend/evaluation/README.md). Deployment is outside this demo.
