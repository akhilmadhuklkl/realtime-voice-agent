# API Contracts and Session Lifecycle

This document defines the first version of the local application API. Executable request and response models live in `backend/app/contracts.py`. Session, mock turn, WebRTC signaling, availability, Realtime tool, and confirmation routes are implemented in `backend/app/main.py`.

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

`mode` accepts `mock` or `realtime` and defaults to `mock`. Mock mode starts active. Realtime mode returns `created` while the browser negotiates WebRTC.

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

### Connect a Realtime session

`POST /api/v1/sessions/{session_id}/realtime-offer` accepts the browser’s SDP offer as raw `application/sdp` and returns the provider SDP answer as `application/sdp`. FastAPI sends the offer and fixed server-owned session configuration to OpenAI’s unified WebRTC endpoint. `OPENAI_API_KEY` is read only by the backend. The browser never receives the standard API key or an ephemeral client key. A successful handshake moves the session from `created` to `active`. Missing configuration returns `503 provider_not_configured`; provider failure returns a sanitized `502 provider_unavailable` and marks the session failed.

The `OPENAI_REALTIME_MODEL` setting defaults to `gpt-realtime-2.1`. The browser establishes the peer connection and data channel, then sends text or microphone audio directly to the provider. The backend’s SDP handshake remains the trust boundary for initialization.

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

### Execute a Realtime scheduling tool

`POST /api/v1/sessions/{session_id}/tools` accepts only `list_availability` and `propose_booking` calls from an active realtime session. The backend validates the tool name and arguments, executes the existing appointment tool, and returns a result for the WebRTC data channel. Booking proposals remain pending. The frontend returns the tool result to the model, while the user confirms or declines through the separate confirmation endpoint above. This keeps booking authority on the backend even though provider events arrive in the browser.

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

Realtime provider event payloads remain provider-specific and arrive on the WebRTC data channel. The browser currently interprets audio transcript deltas and completed function-call events. If a normalized, persisted application event stream is added later, it will use this envelope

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

Mock and Realtime flows support availability reads and new booking proposals. A separate confirmation request must identify a pending proposal and explicitly confirm it. The backend revalidates session state, proposal state, and slot availability before applying the booking. A tool call, model output, or spoken response alone is never confirmation.

The first mock implementation supports only new bookings. Changing and cancelling appointments remain future work. Session state, proposals, and bookings currently live in process memory, so restarting the backend clears them. PostgreSQL persistence is scheduled later.

## Error codes

Initial stable codes are `invalid_request`, `invalid_sdp_offer`, `invalid_tool_arguments`, `invalid_session_mode`, `session_not_found`, `session_not_active`, `session_not_ready`, `proposal_not_found`, `slot_unavailable`, `provider_not_configured`, `provider_unavailable`, `session_failed`, and `internal_error`. HTTP status codes are `400` for invalid requests, `404` for unknown resources, `409` for state conflicts, `502` for provider failures, `503` for missing server configuration, and `500` for unexpected server failures. Retryable is true only when the same request may succeed later without changing its meaning.
