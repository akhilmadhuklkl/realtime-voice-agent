# API Contracts and Session Lifecycle

This document defines the first version of the local application API. Executable request and response models live in `backend/app/contracts.py`. The initial session, mock turn, availability, and confirmation routes are implemented in `backend/app/main.py`.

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

`mode` accepts `mock` or `realtime` and defaults to `mock`. Mock mode is implemented. Realtime mode returns `501 adapter_unavailable` until secure provider session initialization is implemented.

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

### Read a session

`GET /api/v1/sessions/{session_id}` returns the same session representation. Unknown IDs return `404` with code `session_not_found`.

### End a session

`DELETE /api/v1/sessions/{session_id}` ends a created or active session and returns `200` with the updated session. Repeating the request for an already ended session returns the same ended representation. A failed session remains failed. Unknown IDs return `404`.

### Submit a mock turn

`POST /api/v1/sessions/{session_id}/turns`

```json
{ "text": "Check appointment availability" }
```

Text is trimmed and must contain 1–2000 characters. The mock provider recognizes availability questions and requests to book a listed slot ID. Other text receives a deterministic guidance response. A successful response includes `user_text`, `assistant_text`, and `tool_events`. A booking request returns a `proposal` with `status: "pending"` and does not reserve or book the slot yet.

### List mock availability

`GET /api/v1/sessions/{session_id}/appointments/availability` returns the currently free mock slots for an active session. The process-local mock tool makes 30-minute slots on the next five weekdays, at 09:00, 13:00, and 16:00 UTC. Confirmed slots are removed from availability for the lifetime of the process.

### Confirm or decline a proposal

`POST /api/v1/sessions/{session_id}/proposals/{proposal_id}/confirm`

```json
{ "confirmed": true }
```

Only `confirmed: true` books the proposed slot and returns a `booking_id`. `false` marks the proposal declined. Unknown or cross-session proposals return `404`. A slot confirmed by another proposal returns `409 slot_unavailable`. Repeating confirmation for a terminal proposal returns its existing result and does not create another booking.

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

## Realtime event envelope

Provider event payloads are provider-specific and will be translated behind the voice adapter. Events exposed to the UI use a stable envelope

```json
{
  "event_id": "e637fd93-825c-4804-bb70-1044e21b31c5",
  "session_id": "69f7a3a7-9638-41a7-bcec-44732b3887b8",
  "sequence": 12,
  "type": "session.status",
  "occurred_at": "2026-12-21T00:00:01Z",
  "data": { "status": "active" }
}
```

The sequence is increasing within a session. Planned event types include `session.status`, `transcript.partial`, `transcript.final`, `assistant.speech.started`, `assistant.speech.ended`, `tool.started`, `tool.completed`, and `error`. Events must not expose provider credentials. Raw audio is not included in the persisted event history by default.

## Booking safety boundary

The current mock appointment flow supports availability reads and new booking proposals. A separate confirmation request must identify a pending proposal and explicitly confirm it. The backend revalidates session state, proposal state, and slot availability before applying the booking. A tool call or model output alone is never confirmation.

The first mock implementation supports only new bookings. Changing and cancelling appointments remain future work. Session state, proposals, and bookings currently live in process memory, so restarting the backend clears them. PostgreSQL persistence is scheduled later.

## Error codes

Initial stable codes are `invalid_request`, `session_not_found`, `session_not_active`, `proposal_not_found`, `slot_unavailable`, `session_failed`, `adapter_unavailable`, and `internal_error`. HTTP status codes are `400` for invalid requests, `404` for unknown resources, `409` for state conflicts, `500` for unexpected server failures, and `501` for deferred realtime support. Retryable is true only when the same request may succeed later without changing its meaning.
