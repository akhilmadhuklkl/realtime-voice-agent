"""FastAPI application and local mock voice endpoints."""

from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.contracts import (
    AppointmentProposal,
    AppointmentSlot,
    ConfirmProposalRequest,
    CreateSessionRequest,
    ErrorDetail,
    ErrorResponse,
    RealtimeToolRequest,
    RealtimeToolResponse,
    SessionEventCreate,
    SessionEventResponse,
    SessionMode,
    SessionResponse,
    SessionStatus,
    ToolEvent,
    TurnRequest,
    TurnResponse,
)
from app.database import create_session_factory
from app.mock_services import (
    MockVoiceProvider,
    ProposalNotFoundError,
    SessionInactiveError,
    SessionNotFoundError,
    SlotUnavailableError,
)
from app.realtime_provider import (
    GeminiRealtimeProvider,
    RealtimeProviderError,
    RealtimeProviderNotConfigured,
)
from app.repositories import DatabaseAppointmentTool, DatabaseSessionStore

app = FastAPI(
    title="Realtime Voice Agent API",
    version="0.1.0",
    description="Local-first realtime voice agent API with deterministic mock scheduling.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_origin_regex=r"http://(?:localhost|127\.0\.0\.1)(?::\d{1,5})?",
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

session_factory = create_session_factory(settings.database_url)
sessions = DatabaseSessionStore(session_factory)
appointments = DatabaseAppointmentTool(session_factory)
mock_provider = MockVoiceProvider(appointments)
realtime_provider = GeminiRealtimeProvider(
    settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None,
    settings.gemini_live_model,
)


@app.exception_handler(HTTPException)
async def handle_http_error(_request: Request, error: HTTPException) -> JSONResponse:
    detail = error.detail if isinstance(error.detail, dict) else {}
    code = str(detail.get("code", "internal_error"))
    message = str(detail.get("message", "The request could not be completed."))
    payload = ErrorResponse(
        error=ErrorDetail(
            code=code, message=message, retryable=bool(detail.get("retryable", False))
        ),
        request_id=uuid4(),
    )
    return JSONResponse(status_code=error.status_code, content=payload.model_dump(mode="json"))


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _request: Request, _error: RequestValidationError
) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorDetail(
            code="invalid_request", message="The request body or parameters are invalid."
        ),
        request_id=uuid4(),
    )
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST, content=payload.model_dump(mode="json")
    )


def _raise_session_not_found() -> None:
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "session_not_found", "message": "The session was not found."},
    )


def _require_active(session_id: UUID) -> SessionResponse:
    try:
        return sessions.require_active(session_id)
    except SessionNotFoundError:
        _raise_session_not_found()
    except SessionInactiveError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "session_not_active", "message": "The session is not active."},
        ) from error


@app.post("/api/v1/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(payload: CreateSessionRequest | None = None) -> SessionResponse:
    """Allocate a mock session or begin a realtime session handshake."""
    session_request = payload or CreateSessionRequest()
    return sessions.create(session_request.mode)


@app.post("/api/v1/sessions/{session_id}/realtime-credentials")
async def create_realtime_credentials(session_id: UUID) -> dict[str, str]:
    """Create a single-use Gemini token without exposing the permanent API key."""
    try:
        session = sessions.get(session_id)
    except SessionNotFoundError:
        _raise_session_not_found()
    if session.mode is not SessionMode.REALTIME or session.status is not SessionStatus.CREATED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "session_not_ready",
                "message": "This session is not waiting for a realtime connection.",
            },
        )
    try:
        token = await realtime_provider.create_ephemeral_token()
        active_session = sessions.activate(session_id)
    except RealtimeProviderNotConfigured as error:
        sessions.fail(session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "provider_not_configured",
                "message": "Realtime mode needs GEMINI_API_KEY in the backend environment.",
            },
        ) from error
    except RealtimeProviderError as error:
        sessions.fail(session_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "provider_unavailable",
                "message": "The realtime provider could not initialize this session.",
                "retryable": True,
            },
        ) from error
    except SessionInactiveError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "session_not_active",
                "message": "The session ended while the realtime connection was starting.",
            },
        ) from error
    return JSONResponse(
        content={"token": token, "model": settings.gemini_live_model},
        headers={"Cache-Control": "no-store", "X-Session-Status": active_session.status.value},
    )


@app.get("/api/v1/sessions/{session_id}", response_model=SessionResponse)
async def get_session(session_id: UUID) -> SessionResponse:
    """Read session state."""
    try:
        return sessions.get(session_id)
    except SessionNotFoundError:
        _raise_session_not_found()


@app.get("/api/v1/sessions", response_model=list[SessionResponse])
async def list_sessions(limit: int = 50) -> list[SessionResponse]:
    return sessions.list(max(1, min(limit, 100)))


@app.post(
    "/api/v1/sessions/{session_id}/events", response_model=SessionEventResponse, status_code=201
)
async def add_session_event(session_id: UUID, payload: SessionEventCreate) -> SessionEventResponse:
    try:
        event = sessions.record_event(
            session_id, payload.event_type, payload.role, payload.text, payload.data
        )
    except SessionNotFoundError:
        _raise_session_not_found()
    return SessionEventResponse(**event)


@app.get("/api/v1/sessions/{session_id}/events", response_model=list[SessionEventResponse])
async def list_session_events(session_id: UUID) -> list[SessionEventResponse]:
    try:
        return [SessionEventResponse(**event) for event in sessions.events(session_id)]
    except SessionNotFoundError:
        _raise_session_not_found()


@app.delete("/api/v1/sessions/{session_id}", response_model=SessionResponse)
async def end_session(session_id: UUID) -> SessionResponse:
    """End a session. Repeating the request is safe."""
    try:
        return sessions.end(session_id)
    except SessionNotFoundError:
        _raise_session_not_found()


@app.post("/api/v1/sessions/{session_id}/turns", response_model=TurnResponse)
async def submit_turn(session_id: UUID, payload: TurnRequest) -> TurnResponse:
    """Process one text turn through the deterministic mock voice provider."""
    _require_active(session_id)
    try:
        response = mock_provider.respond(session_id, payload.text)
        sessions.record_event(session_id, "transcript", "user", payload.text)
        sessions.record_event(session_id, "transcript", "assistant", response.assistant_text)
        for event in response.tool_events:
            sessions.record_event(session_id, "tool", "tool", data=event.model_dump(mode="json"))
        if response.proposal:
            sessions.record_event(
                session_id, "booking", "tool", data=response.proposal.model_dump(mode="json")
            )
        return response
    except SlotUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "slot_unavailable",
                "message": "That appointment slot is no longer available.",
            },
        ) from error


@app.get(
    "/api/v1/sessions/{session_id}/appointments/availability",
    response_model=list[AppointmentSlot],
)
async def list_availability(session_id: UUID) -> list[AppointmentSlot]:
    """Return mock appointment slots for an active session."""
    _require_active(session_id)
    return appointments.available()


@app.post(
    "/api/v1/sessions/{session_id}/proposals/{proposal_id}/confirm",
    response_model=AppointmentProposal,
)
async def confirm_proposal(
    session_id: UUID, proposal_id: UUID, payload: ConfirmProposalRequest
) -> AppointmentProposal:
    """Explicitly confirm or decline a pending booking proposal."""
    _require_active(session_id)
    try:
        proposal = appointments.confirm(session_id, proposal_id, payload.confirmed)
        sessions.record_event(session_id, "booking", "tool", data=proposal.model_dump(mode="json"))
        return proposal
    except ProposalNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "proposal_not_found", "message": "The proposal was not found."},
        ) from error
    except SlotUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "slot_unavailable",
                "message": "That appointment slot is no longer available.",
            },
        ) from error


@app.post(
    "/api/v1/sessions/{session_id}/tools",
    response_model=RealtimeToolResponse,
)
async def execute_realtime_tool(
    session_id: UUID, payload: RealtimeToolRequest
) -> RealtimeToolResponse:
    """Validate and execute an allowlisted Realtime tool call on the backend."""
    session = _require_active(session_id)
    if session.mode is not SessionMode.REALTIME:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "invalid_session_mode",
                "message": "This tool endpoint requires a realtime session.",
            },
        )
    if payload.name == "list_availability":
        if payload.arguments:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "invalid_tool_arguments",
                    "message": "Availability takes no arguments.",
                },
            )
        available_slots = appointments.available()
        result = RealtimeToolResponse(
            name=payload.name,
            result={"slots": [slot.model_dump(mode="json") for slot in available_slots]},
            tool_event=ToolEvent(
                name=payload.name,
                status="completed",
                summary=f"Found {len(available_slots)} available slots",
            ),
        )
        sessions.record_event(session_id, "tool", "tool", data=result.model_dump(mode="json"))
        return result

    slot_id = payload.arguments.get("slot_id")
    if set(payload.arguments) != {"slot_id"} or not isinstance(slot_id, str) or not slot_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_tool_arguments", "message": "A valid slot_id is required."},
        )
    try:
        proposal = appointments.propose(session.id, slot_id)
    except SlotUnavailableError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "slot_unavailable",
                "message": "That appointment slot is no longer available.",
            },
        ) from error
    result = RealtimeToolResponse(
        name=payload.name,
        result={
            "proposal": proposal.model_dump(mode="json"),
            "confirmation_required": True,
        },
        tool_event=ToolEvent(
            name=payload.name,
            status="awaiting_confirmation",
            summary="Booking proposal created and requires user confirmation",
        ),
    )
    sessions.record_event(session_id, "tool", "tool", data=result.model_dump(mode="json"))
    return result


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok"}

