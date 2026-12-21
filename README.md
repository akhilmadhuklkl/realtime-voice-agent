# Realtime Voice Agent

A portfolio project exploring safe, low-latency spoken interaction with an AI agent. The local-first MVP will let a user speak with an appointment-scheduling assistant, inspect the live transcript and tool activity, and confirm before a booking is created or changed.

**Deployment is intentionally deferred.** This repository is for local development, evaluation, and a reproducible portfolio demonstration.

## Project status

Scope and success criteria are recorded in [PROJECT_SCOPE.md](PROJECT_SCOPE.md). The API contract and session lifecycle are defined in [API_CONTRACTS.md](API_CONTRACTS.md). The local workspace supports mock sessions, browser speech input with a text fallback, transcript display, availability lookup, and booking proposals that require explicit confirmation. Gemini Live realtime voice uses server-minted ephemeral tokens. Session activity and booking state persist in PostgreSQL. Follow the [local demo script](DEMO_SCRIPT.md) for a portfolio walkthrough.

## Planned stack

- Next.js 16, React 19, TypeScript, and Tailwind CSS
- Python 3.13+, FastAPI, and Pydantic
- Google Gemini Live API over browser WebSocket for speech-to-speech interaction
- PostgreSQL, SQLAlchemy 2, and Alembic for persistent session and booking data
- pytest and Ruff for backend checks, and Playwright for browser workflow tests
- Docker Compose for local supporting services

The live provider is isolated behind a backend adapter, and deterministic mock sessions support tests and offline UI development. Frontend and backend dependencies are pinned in their lockfiles.

## MVP scope

1. Start and end a browser voice session with clear microphone and connection states.
2. Show user and agent transcript events, including partial and final transcription where supported.
3. Support natural turn-taking and interruption of agent playback.
4. Offer mock appointment availability through a validated backend tool.
5. Require explicit confirmation before creating or changing a booking.
6. Persist sessions, transcript events, and bookings locally.
7. Record tool calls, failures, and timing for evaluation and debugging.

Out of scope for this phase are production deployment, real appointment-provider integrations, telephony, and autonomous consequential actions.

See [PROJECT_SCOPE.md](PROJECT_SCOPE.md) for the complete use case, safety boundaries, out-of-scope items, and success criteria.

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component view, session and booking flows, trust boundaries, observability approach, and design consequences. Key choices are recorded in [docs-adr.md](docs-adr.md).

See [API_CONTRACTS.md](API_CONTRACTS.md) for the implemented session endpoints, lifecycle rules, error envelopes, and realtime event format.

## Project documentation

- [Project scope and success criteria](PROJECT_SCOPE.md)
- [System architecture and trust boundaries](ARCHITECTURE.md)
- [API contracts](API_CONTRACTS.md)
- [Architecture decisions](docs-adr.md)
- [Local portfolio demo walkthrough](DEMO_SCRIPT.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [Security policy](SECURITY.md)
- [Backend evaluation and synthetic audio baseline](backend/evaluation/README.md)

## Local setup

Prerequisites: Python 3.13+, Node.js 22 LTS, pnpm 11, uv, Docker Desktop, and an API key for live provider testing. Mock mode should work without a provider key.

From the repository root, install frontend dependencies with `pnpm install` and backend dependencies with `uv --cache-dir backend/.uv-cache --directory backend sync --locked --no-install-project --group dev`. The no-install-project option keeps local development from building the distributable package. Copy `.env.example` to `.env` for local settings. Realtime mode needs `GEMINI_API_KEY` in the root `.env` file. Keep it backend-only and never use a `NEXT_PUBLIC_` variable for it. Start PostgreSQL with `docker compose up -d postgres`, then apply the schema from `backend` with `uv run --no-sync python -m alembic upgrade head`.

Run the API with `pnpm dev:api` and the frontend with `pnpm dev:web`. The API health endpoint is available at `http://localhost:8000/health`. For browser testing, install a browser with `pnpm --dir frontend exec playwright install chromium`. Run checks with `pnpm lint:api`, `pnpm test:api`, `pnpm lint:web`, `pnpm typecheck:web`, `pnpm build`, and `pnpm test:e2e`. The E2E test uses a disposable SQLite file and does not alter the local PostgreSQL demo data. It uses installed Chrome on Windows by default, and Playwright Chromium on CI.

Mock and realtime voice sessions are available locally. Gemini Live mode requires `GEMINI_API_KEY` in the root `.env` file. The free-tier-compatible model may be subject to Google AI Studio eligibility and quotas. Session, transcript, proposal, and booking persistence uses PostgreSQL. Never commit `.env` files or credentials. The mock evaluation reports task pass rate, tool accuracy, response completeness, transcript persistence integrity, and mock-provider response latency. An opt-in five-clip synthetic speech benchmark measures Gemini Live transcription WER/CER and exact-match rate, plus observed transcript and response-start latency. See [backend evaluation](backend/evaluation/README.md) for the current baseline and limitations. Live provider calls consume quota and may incur charges.

## Quality and portfolio requirements

- Automated tests cover tool validation, confirmation rules, provider adapter behavior, and failure paths.
- Keyboard access includes a skip link, visible focus indicators, announced voice-mode selection, and reduced-motion support.
- Playwright verifies the browser mock session, availability, pending proposal safety boundary, explicit confirmation, session end, the browser speech-permission-denied recovery, and mock speech playback cancellation. Actual Gemini Live microphone permission denial and provider-driven audio interruption remain manual browser checks.
- CI runs formatting/lint, backend and frontend tests, type checking, and a production build.
- Documentation includes architecture, security boundaries, evaluation methodology, setup, troubleshooting, and a local demo script.
- Evaluation reports task completion, tool correctness, response completeness, transcript persistence integrity, and deterministic mock-turn latency. An opt-in synthetic labeled audio benchmark records transcription quality and live response-start latency.

GitHub Actions applies the migration to PostgreSQL, runs backend and browser workflow tests, checks frontend lint and types, and builds the production frontend on pushes and pull requests targeting `main`.

## Roadmap

- [x] Define API contracts and session lifecycle
- [x] Build mock provider and appointment tool
- [x] Create the browser voice workspace and transcript UI
- [x] Add realtime provider adapter and secure session initialization
- [x] Add persistence, migrations, evaluation, and CI
- [x] Complete local demo and portfolio documentation
- [ ] Consider deployment in a later phase

## License

License selection remains deferred. Until a license is added, standard copyright restrictions apply to reuse of this source.
