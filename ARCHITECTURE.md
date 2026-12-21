# System Architecture

## Status

Architecture for the local MVP. Deployment is intentionally deferred.

## Context

The application needs to support a natural spoken conversation in the browser while keeping appointment rules and provider credentials under backend control. Local development and automated tests must also work without a live speech provider.

## Component view

```text
┌─────────────────────────────────────┐
│ Next.js browser workspace           │
│ Session controls · transcript       │
│ tool activity · confirmation UI     │
└───────────────┬─────────────────────┘
                │ HTTPS JSON
                ▼
┌─────────────────────────────────────┐
│ FastAPI application                 │
│ session setup · request validation  │
│ appointment policy · tool execution│
│ persistence · structured events     │
└──────────┬─────────────┬────────────┘
           │             │ SQLAlchemy 2 / Alembic
           │             ▼
           │       ┌───────────────┐
           │       │ PostgreSQL    │
           │       └───────────────┘
           │
           │ server-side ephemeral-token minting
           ▼
┌─────────────────────────────────────┐
│ Realtime provider adapter           │
│ live provider or deterministic mock │
└─────────────────────────────────────┘

Browser ⇄ provider: Gemini Live WebSocket audio and realtime events
Browser ⇄ FastAPI: HTTPS API for session setup, history, and confirmation
FastAPI ⇄ provider: trusted server-side session and tool control
```

The browser streams microphone audio to Gemini Live over its stateful WebSocket protocol using the Google Gen AI SDK. FastAPI mints a single-use, short-lived token with a fixed Gemini model, instructions, and tool configuration. The permanent Gemini API key never enters the browser. The browser handles PCM audio conversion and provider events, then forwards allowlisted tool requests to FastAPI, which validates and executes appointment operations. The selected model is `gemini-4-live`, the free-tier-compatible Live API model. Account eligibility and usage quotas are controlled by Google AI Studio.

## Main flows

### Start a session

1. The user starts a voice session. The browser requests microphone permission and reports whether access succeeds.
2. The browser asks FastAPI to initialize a session.
3. FastAPI creates a session record and configures either the live provider or mock adapter.
4. For live voice, FastAPI mints a restricted ephemeral token and the browser establishes a Gemini Live WebSocket session. For mock mode, a deterministic local adapter supplies events for tests and UI development.
5. Session and connection state remain visible.

### Spoken conversation

1. Browser audio worklet captures microphone samples, downsamples them to 16 kHz PCM, and streams them to Gemini Live.
2. Gemini Live events return over the WebSocket. The browser plays 24 kHz PCM output and updates transcript and tool state.
3. The user can interrupt agent speech. The client cancels current playback according to provider events and records the resulting turn state.
4. The UI displays partial and final transcript events where supported.

### Appointment tool and confirmation

1. The provider may request an appointment tool operation.
2. FastAPI validates the tool name, schema, session context, and business rules. The provider does not access the database directly.
3. Availability checks can return mock slots. A create, change, or cancellation operation becomes a pending proposal.
4. The UI presents the exact proposed change. Only explicit user confirmation authorizes FastAPI to apply it.
5. FastAPI revalidates the proposal and persists the result. It returns a structured success or failure event for the transcript and activity view.

### End session and history

The user can end the session at any time. The backend marks it ended and stores session metadata, completed transcript events, and tool or booking outcomes in PostgreSQL. Raw audio and provider timing data are not persistently collected by default.

## Trust boundaries

- Browser input is untrusted. Validate every API request and provider tool argument on the backend.
- Provider output is untrusted. Treat tool requests as proposals and apply backend policy before any operation.
- The backend verifies explicit confirmation against the pending action before writing a booking.
- Store the permanent provider credential only in backend environment configuration. The browser receives a single-use short-lived Gemini token. Never expose the permanent key in browser bundles, API responses, or logs.
- Keep real personal audio and transcripts out of fixtures and version control.
- Mock and live adapters share an application-facing contract so tests can verify the same policy in both modes.

## Local development and testing

Docker Compose runs PostgreSQL locally. FastAPI and Next.js run as separate development processes. The mock adapter supports predictable conversation events and appointment outcomes without external credentials. Automated tests inject fakes at the provider boundary and avoid depending on live API availability.

## Observability

Use a generated request or session correlation ID across API calls, provider events, and tool execution. Record structured event types, outcomes, and timings while excluding secrets and unnecessary audio or transcript content from logs. Evaluation reports use synthetic test scenarios.

## Consequences

- Gemini Live WebSocket serves the interactive browser voice path, and the backend mints restricted ephemeral tokens while keeping the permanent API key private.
- A backend-owned tool boundary enables confirmation and validation enforcement.
- An adapter permits mock-mode development and provider replacement, with provider-specific event translation maintained at the boundary.
- PostgreSQL provides durable local session and booking history, with migrations managed by Alembic.
- This design describes local development. Hosting and production operations remain deferred.

See [Architecture Decision Records](docs-adr.md) for the decisions behind this design.
