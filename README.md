# Realtime Voice Agent

A portfolio project exploring safe, low-latency spoken interaction with an AI agent. The local-first MVP will let a user speak with an appointment-scheduling assistant, inspect the live transcript and tool activity, and confirm before a booking is created or changed.

**Deployment is intentionally deferred.** This repository is for local development, evaluation, and a reproducible portfolio demonstration.

## Project status

Scope and success criteria are recorded in [PROJECT_SCOPE.md](PROJECT_SCOPE.md). The API contract and session lifecycle are defined in [API_CONTRACTS.md](API_CONTRACTS.md). The local workspace supports mock sessions, browser speech input with a text fallback, transcript display, availability lookup, and booking proposals that require explicit confirmation. The local workspace now supports Gemini Live realtime voice through server-minted ephemeral tokens. Persistence remains to come.

## Planned stack

- Next.js 16, React 19, TypeScript, and Tailwind CSS
- Python 3.13+, FastAPI, and Pydantic
- Google Gemini Live API over browser WebSocket for speech-to-speech interaction
- PostgreSQL, SQLAlchemy 2, and Alembic for persistent session and booking data
- pytest and Ruff for backend checks, Vitest for frontend unit tests, and Playwright for browser flows
- Docker Compose for local supporting services

The realtime provider will sit behind an integration boundary so deterministic mock sessions can be used for tests and offline UI development. Pin exact compatible dependency versions in lockfiles as implementation begins.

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

See [API_CONTRACTS.md](API_CONTRACTS.md) for session endpoints, lifecycle rules, error envelopes, and the planned realtime event format.

## Local setup

Prerequisites: Python 3.13+, Node.js 22 LTS, pnpm 11, uv, Docker Desktop, and an API key for live provider testing. Mock mode should work without a provider key.

From the repository root, install frontend dependencies with `pnpm install` and backend dependencies with `uv --cache-dir backend/.uv-cache --directory backend sync --group dev`. Copy `.env.example` to `.env` for local settings. Realtime mode needs `GEMINI_API_KEY` in the root `.env` file. Keep it backend-only and never use a `NEXT_PUBLIC_` variable for it. Start PostgreSQL with `docker compose up -d postgres` when working on persistence.

Run the API with `pnpm dev:api` and the frontend with `pnpm dev:web`. The API health endpoint is available at `http://localhost:8000/health`. Run the initial checks with `pnpm lint:api`, `pnpm test:api`, `pnpm lint:web`, `pnpm typecheck:web`, and `pnpm build`.

Mock and realtime voice sessions are available locally. Gemini Live mode requires `GEMINI_API_KEY` in the root `.env` file. The free-tier-compatible model may be subject to Google AI Studio eligibility and quotas. Persistent session and booking storage remain to be implemented. Never commit `.env` files or credentials.

## Quality and portfolio requirements

- Automated tests cover tool validation, confirmation rules, provider adapter behavior, and failure paths.
- End-to-end tests cover permission denial, a complete mock booking, cancellation, and interruption behavior where browser support permits.
- CI runs formatting/lint, backend and frontend tests, type checking, and a production build.
- Documentation will include architecture, threat boundaries, evaluation methodology, setup, troubleshooting, and a short demo script.
- Evaluation will report task completion, tool correctness, response-start latency, and transcript quality for a documented test set.

GitHub Actions runs backend lint, tests, and Python compilation, plus frontend lint, type checking, and production build on pushes and pull requests targeting `main`.

## Roadmap

- [x] Define API contracts and session lifecycle
- [x] Build mock provider and appointment tool
- [x] Create the browser voice workspace and transcript UI
- [x] Add realtime provider adapter and secure session initialization
- [ ] Add persistence, migrations, evaluation, and CI
- [ ] Complete local demo and portfolio documentation
- [ ] Consider deployment in a later phase

## License

License selection is deferred until the project is ready for public source release.
