# Architecture Decision Records

This index records decisions that shape the project. Decisions can be revisited when implementation evidence or project requirements change. Revisions should explain the new evidence and migration impact.

## Accepted

### ADR-0001: Use browser WebRTC for live voice sessions

- **Status:** Superseded by ADR-0006
- **Decision:** Use browser WebRTC for realtime microphone audio and generated speech. Use the associated realtime event channel for transcript and turn events.
- **Reason:** The project focuses on interactive speech, responsive turn-taking, and interruption behavior in a browser.
- **Boundary:** The browser sends its SDP offer to FastAPI. FastAPI proxies the unified WebRTC handshake with its server-only API key and returns the SDP answer. The standard key is never sent to the browser.
- **Consequence:** The browser must handle microphone permission, WebRTC lifecycle, and recoverable connection errors.

### ADR-0002: Keep provider access behind an adapter

- **Status:** Accepted
- **Decision:** Define an application-facing voice provider contract with live and deterministic mock implementations.
- **Reason:** UI and backend policy tests need to run without provider credentials or network access, and the provider should be replaceable without rewriting appointment rules.
- **Consequence:** Provider-specific audio and event formats require translation at the adapter boundary.

### ADR-0003: Keep appointment policy and writes on the backend

- **Status:** Accepted
- **Decision:** FastAPI validates tool requests and owns all reads and writes for appointment operations. Booking changes require a pending proposal followed by explicit user confirmation.
- **Reason:** Model or provider tool requests are not authorization. The backend needs to enforce validation and confirmation consistently.
- **Consequence:** The UI must render the proposed action and send a distinct confirmation request. The backend revalidates before applying it.

### ADR-0004: Use PostgreSQL for local persistence

- **Status:** Accepted for the local MVP
- **Decision:** Persist session metadata, transcript events, tool outcomes, and mock appointments in PostgreSQL with SQLAlchemy 2 and Alembic migrations.
- **Reason:** The portfolio application should demonstrate relational data modeling, persistence, and repeatable local setup.
- **Consequence:** Local development requires Docker Desktop or a compatible local PostgreSQL service.

### ADR-0005: Use the unified WebRTC session handshake

- **Status:** Superseded by ADR-0006
- **Decision:** The browser sends its WebRTC SDP offer to FastAPI. FastAPI sends a server-owned session configuration and the offer to OpenAI's `/v1/realtime/calls` endpoint, then returns the SDP answer. The browser does not receive a standard or ephemeral API key.
- **Reason:** This keeps the long-lived credential on the backend and lets the backend set fixed model instructions and an allowlisted tool set during session initialization.
- **Consequence:** FastAPI handles one provider request during connection setup and must return sanitized errors. Voice media and realtime events then travel between the browser and OpenAI over WebRTC.

### ADR-0006: Use Gemini Live with a backend-minted ephemeral token

- **Status:** Accepted for the local Realtime integration
- **Decision:** Use Google Gemini Live over its stateful WebSocket protocol. FastAPI mints a single-use short-lived token restricted to the configured model and server-owned instructions and tools. The browser uses the Google Gen AI SDK and never receives the permanent API key.
- **Reason:** The project is moving to a free-tier-compatible Live model for initial experimentation. Google documents the `gemini-4-live` model for free-tier projects in the legacy Live API. This project uses that documented Live WebSocket route.
- **Consequence:** The browser handles PCM capture, playback, and provider events. Free-tier eligibility and quotas depend on the Google AI Studio project. OpenAI may be added as another provider later behind the same app-level tool policy.

## Proposed and deferred

- Exact dependency versions and lockfile format will be chosen during project setup.
- Multi-user authentication is outside the initial local MVP. Session ownership boundaries still need explicit design before implementation.
- Deployment, hosting, scaling, and production operations are deferred.
