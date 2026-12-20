# Realtime Voice Agent

A portfolio project exploring safe, low-latency spoken interaction with an AI agent. The local-first MVP will let a user speak with an appointment-scheduling assistant, inspect the live transcript and tool activity, and confirm before a booking is created or changed.

**Deployment is intentionally deferred.** This repository is for local development, evaluation, and a reproducible portfolio demonstration.

## Project status

Scope and success criteria are recorded in [PROJECT_SCOPE.md](PROJECT_SCOPE.md). The repository foundation is in place, and application implementation has not started.

## Planned stack

- Next.js 16, React 19, TypeScript, and Tailwind CSS
- Python 3.13+, FastAPI, and Pydantic
- OpenAI Realtime API over browser WebRTC for speech-to-speech interaction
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

```text
Next.js browser workspace
  ├─ microphone and speaker via WebRTC
  ├─ transcript and session controls
  └─ REST calls for history and confirmations
          │
          ├── WebRTC audio and realtime events ── Realtime speech provider
          │
          └── HTTPS/JSON ── FastAPI service
                               ├─ session authorization and configuration
                               ├─ validated appointment tools and confirmation rules
                               └─ SQLAlchemy ── PostgreSQL
```

Provider credentials remain on the backend. The browser receives only the scoped, short-lived session access needed to establish a realtime connection. Backend authorization and business rules remain authoritative for tool execution.

## Local setup

Prerequisites: Python 3.13+, Node.js 22 LTS, pnpm, Docker Desktop, and an API key for live provider testing. Mock mode should work without a provider key.

The application code is not implemented yet. Start the local database with `docker compose up -d postgres`. Copy `.env.example` to `.env` for local configuration, then use the documented backend and frontend commands that will be added with the first implementation milestone. Never commit `.env` files or credentials. Mock mode should work without a provider key.

## Quality and portfolio requirements

- Automated tests cover tool validation, confirmation rules, provider adapter behavior, and failure paths.
- End-to-end tests cover permission denial, a complete mock booking, cancellation, and interruption behavior where browser support permits.
- CI runs formatting/lint, backend and frontend tests, type checking, and a production build.
- Documentation will include architecture, threat boundaries, evaluation methodology, setup, troubleshooting, and a short demo script.
- Evaluation will report task completion, tool correctness, response-start latency, and transcript quality for a documented test set.

## Roadmap

- [ ] Define API contracts and session lifecycle
- [ ] Build mock provider and appointment tool
- [ ] Create the browser voice workspace and transcript UI
- [ ] Add realtime provider adapter and secure session initialization
- [ ] Add persistence, migrations, evaluation, and CI
- [ ] Complete local demo and portfolio documentation
- [ ] Consider deployment in a later phase

## License

License selection is deferred until the project is ready for public source release.
