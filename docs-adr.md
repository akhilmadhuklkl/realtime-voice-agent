# Architecture Decision Records

This index records decisions that shape the project. Decisions can be revisited when implementation evidence or project requirements change. Revisions should explain the new evidence and migration impact.

## Accepted

### ADR-0001: Use browser WebRTC for live voice sessions

- **Status:** Accepted for the local MVP
- **Decision:** Use browser WebRTC for realtime microphone audio and generated speech. Use the associated realtime event channel for transcript and turn events.
- **Reason:** The project focuses on interactive speech, responsive turn-taking, and interruption behavior in a browser.
- **Boundary:** FastAPI initializes sessions and protects the provider key. The browser receives only provider-supported short-lived access needed for the session.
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

## Proposed and deferred

- Exact dependency versions and lockfile format will be chosen during project setup.
- Multi-user authentication is outside the initial local MVP. Session ownership boundaries still need explicit design before implementation.
- Deployment, hosting, scaling, and production operations are deferred.
