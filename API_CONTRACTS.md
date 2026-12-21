# API Contracts and Session Lifecycle

This document defines the first version of the local application API. Executable request and response models live in `backend/app/contracts.py`. Session, event history, mock turn, Gemini Live credential, availability, tool, and confirmation routes are implemented in `backend/app/main.py`.

## Conventions

- API routes use the `/api/v1` prefix. The health check remains `GET /health`.
- JSON field names use `snake_case`.
- Identifiers are UUIDs. Timestamps are ISO 8601 UTC values.
- Unknown request fields are rejected so clients cannot silently rely on unsupported behavior.
- Errors use `{ "error": { "code", "message", "retryable" }, "request_id" }`. Codes are stable lowercase identifiers. Messages are safe to show in the UI and must not contain secrets or stack traces.
- No multi-user authentication is part of this local MVP. Routes must still validate resource IDs and must never accept a session ID as proof of authorization.

## Session endpoints

### Create a session

`POST /api/v1/sessions`

Request body

```json
{ "mode": "mock" }
```

`mode` accepts `mock` or `realtime` and defaults to `mock`. Mock mode starts active. Realtime mode returns `created` while the backend mints a Gemini Live token.

Successful response uses HTTP `201 Created` and returns

```json
{
  "id": "69f7a3a7-9638-41a7-bcec-44732b3887b8",
  "mode": "mock",
  "status": "active",
  "created_at": "2026-12-21T00:00:00Z",
  "ended_at": null
}
```

Mock adapter startup is synchronous, so a successful creation response is already `active`. `created` remains part of the lifecycle contract for adapters that require asynchronous startup.

### Create Gemini Live session credentials

`POST /api/v1/sessions/{session_id}/realtime-credentials` returns a single-use, short-lived Gemini Live token and the selected model. `GEMINI_API_KEY` is used only by the backend. The browser never receives the permanent key. The default model is `gemini-4-live`, Google’s documented free-tier-compatible Live model. Availability and quota are subject to Google AI Studio account and project eligibility.

Successful response

```json
{ "token": "auth_tokens/opaque-short-lived-value", "model": "gemini-4-live" }
```

The response uses `Cache-Control: no-store`. The token is restricted to the configured model and server-owned audio, instruction, and tool configuration. Missing key returns `503 provider_not_configured`. Token creation failure returns a sanitized `502 provider_unavailable` and marks the session failed. The browser then connects to Gemini Live over its stateful WebSocket protocol using the official Google Gen AI SDK.

### Read a session

`GET /api/v1/sessions/{session_id}` returns the same session representation. Unknown IDs return `404` with code `session_not_found`.

`GET /api/v1/sessions?limit=50` returns the newest sessions. The limit is bounded to 1–100.

### Read and record session events

`GET /api/v1/sessions/{session_id}/events` returns persisted events in per-session sequence order. `POST /api/v1/sessions/{session_id}/events` appends a completed event. Supported event types are `transcript`, `tool`, and `booking`. Transcript roles are `user`, `assistant`, `tool`, or `system`. Text is limited to 4,000 characters and structured metadata is stored in `data`.

```json
{
  "event_type": "transcript",
  "role": "user",
  "text": "Check appointment availability",
  "data": {}
}
```

### End a session

`DELETE /api/v1/sessions/{session_id}` ends a created or active session and returns `200` with the updated session. Repeating the request for an already ended session returns the same ended representation. A failed session remains failed. Unknown IDs return `404`.

### Submit a mock turn

`POST /api/v1/sessions/{session_id}/turns`

```json
{ "text": "Check appointment availability" }
```

Text is trimmed and must contain 1–2000 characters. The mock provider recognizes availability questions and requests to book a listed slot ID. Other text receives a deterministic guidance response. A successful response includes `user_text`, `assistant_text`, and `tool_events`. A booking request returns a `proposal` with `status: "pending"` and does not reserve or book the slot yet.

### List mock availability

`GET /api/v1/sessions/{session_id}/appointments/availability` returns the currently free mock slots for an active session. The database-backed mock tool seeds 30-minute slots on the next five weekdays, at 09:00, 13:00, and 16:00 UTC. Confirmed slots remain unavailable across API restarts.

### Confirm or decline a proposal

`POST /api/v1/sessions/{session_id}/proposals/{proposal_id}/confirm`

```json
{ "confirmed": true }
```

Only `confirmed: true` books the proposed slot and returns a `booking_id`. `false` marks the proposal declined. Unknown or cross-session proposals return `404`. A slot confirmed by another proposal returns `409 slot_unavailable`. Repeating confirmation for a terminal proposal returns its existing result and does not create another booking.

### Execute a Realtime scheduling tool

`POST /api/v1/sessions/{session_id}/tools` accepts only `list_availability` and `propose_booking` calls from an active realtime session. The backend validates the tool name and arguments, executes the existing appointment tool, and returns a result for the Gemini Live WebSocket. Booking proposals remain pending. The frontend returns the tool result to the model, while the user confirms or declines through the separate confirmation endpoint above. This keeps booking authority on the backend even though provider events arrive in the browser.

## Lifecycle

```text
created ──► active ──► ended
   │          │
   ├──────────┴──────► failed
   └─────────────────► ended
```

- `created` means the backend has allocated the session and is preparing its adapter.
- `active` means the selected adapter is ready for interaction.
- `ended` is a normal terminal state. The first transition records `ended_at`.
- `failed` is a terminal state reached when startup or an active adapter fails. Failure details are returned through a user-safe error response and stored only in appropriate diagnostics.
- Terminal states cannot be reopened. A new interaction requires a new session ID.
- The client may request end while startup is in progress. The backend ends the session and discards or closes any adapter resources created afterward.

Transition rules are executable through `can_transition_session` and covered by backend tests.

## Persisted session event representation

Realtime provider payloads remain Gemini-specific on the Live WebSocket. The browser persists completed input and output transcript text through the event routes above. Backend tool and booking outcomes are also stored. Partial audio/transcription events and raw audio are not persisted.

```json
{
  "event_id": "e637fd93-825c-4804-bb70-1044e21b31c5",
  "session_id": "69f7a3a7-9638-41a7-bcec-44732b3887b8",
  "sequence": 12,
  "event_type": "transcript",
  "role": "user",
  "text": "Check appointment availability",
  "data": {},
  "occurred_at": "2026-12-21T00:00:01Z"
}
```

## Booking safety boundary

Mock and Realtime flows support availability reads and new booking proposals. A separate confirmation request must identify a pending proposal and explicitly confirm it. The backend revalidates session state, proposal state, and slot availability before applying the booking. A tool call, model output, or spoken response alone is never confirmation.

The first mock implementation supports only new bookings. Changing and cancelling appointments remain future work. Session state, proposals, bookings, and completed activity events use PostgreSQL through SQLAlchemy repositories and Alembic migrations. Raw audio and partial provider transcription events are not stored.

## Error codes

Initial stable codes are `invalid_request`, `invalid_tool_arguments`, `invalid_session_mode`, `session_not_found`, `session_not_active`, `session_not_ready`, `proposal_not_found`, `slot_unavailable`, `provider_not_configured`, `provider_unavailable`, `session_failed`, and `internal_error`. HTTP status codes are `400` for invalid requests, `404` for unknown resources, `409` for state conflicts, `502` for provider failures, `503` for missing server configuration, and `500` for unexpected server failures. Retryable is true only when the same request may succeed later without changing its meaning.
