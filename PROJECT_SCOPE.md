# Project Scope and Success Criteria

## Purpose

Build a portfolio-ready, local-first realtime voice agent that helps a user schedule an appointment through a spoken conversation. The project demonstrates realtime voice interaction, safe tool use, full-stack engineering, evaluation, and clear operational documentation.

Deployment is outside the scope of this project phase.

## Target user and use case

The initial user is a person who wants to check mock appointment availability and book, change, or cancel an appointment by speaking naturally with the agent.

## MVP capabilities

The completed local MVP will allow a user to:

1. Start and end a browser voice session and understand whether microphone access and the connection are active.
2. Speak naturally and receive spoken responses with responsive turn-taking.
3. View the user and agent transcript and inspect tool activity.
4. Ask about mock appointment availability.
5. Review and explicitly confirm any appointment creation or change before it is applied.
6. View session and booking history persisted in a local PostgreSQL database.
7. Use deterministic mock voice and scheduling adapters for development and tests without a provider API key.

## Safety and privacy boundaries

- The backend owns appointment validation, authorization, and booking changes.
- The agent cannot create or change an appointment until the user explicitly confirms the proposed action.
- The standard provider API key stays on the backend. Realtime WebRTC SDP negotiation is proxied by FastAPI. Browser microphone audio is sent directly to the configured realtime provider only after the user starts a realtime session.
- Tests and examples use synthetic appointments and conversations. Do not commit real credentials, personal audio, or private transcripts.
- The application will communicate uncertainty, permission failures, and provider errors clearly.

## Out of scope

- Cloud or production deployment
- Real appointment-provider integrations
- Telephony or outbound calls
- Payments and other high-impact actions
- Persistent collection of real user audio
- Autonomous booking changes without user confirmation

## Success criteria

- A new developer can start the local services and run the mock-mode application using documented steps.
- A user can complete a mock appointment workflow by voice and inspect its transcript and tool events.
- Booking changes are rejected unless validated and explicitly confirmed.
- Microphone denial, unclear requests, provider failures, and unavailable times produce understandable recovery paths.
- Automated checks cover the backend rules, provider boundary, and primary browser workflow.
- A documented evaluation reports task completion, tool correctness, response-start latency, and transcript quality on a reproducible test set.
- Portfolio documentation includes architecture, setup, security boundaries, evaluation, troubleshooting, and a demo script.

## Technology direction

- Next.js 16, React 19, TypeScript, and Tailwind CSS
- Python 3.13+, FastAPI, and Pydantic
- OpenAI Realtime API over browser WebRTC for live speech-to-speech sessions
- A provider adapter with deterministic mock mode
- PostgreSQL, SQLAlchemy 2, and Alembic
- pytest and Ruff, Vitest, and Playwright
- Docker Compose for local supporting services

Exact compatible dependency versions will be selected and locked during project setup.

## Current status

Scope and architecture are recorded. The repository has baseline CI, versioned session contracts, a deterministic in-memory mock API, a browser workspace with mock and realtime voice modes, server-owned realtime tools, transcript display, and explicit booking confirmation. PostgreSQL persistence and broader browser workflow coverage remain to be built.
