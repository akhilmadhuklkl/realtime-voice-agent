"""FastAPI application and local mock voice endpoints."""

from uuid import UUID, uuid4

from fastapi import Body, FastAPI, HTTPException, Request, Response, status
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
    SessionMode,
    SessionResponse,
    SessionStatus,
    ToolEvent,
    TurnRequest,
    TurnResponse,
)
from app.mock_services import (
    AppointmentTool,
    InMemorySessionStore,
    MockVoiceProvider,
    ProposalNotFoundError,
    SessionInactiveError,
    SessionNotFoundError,
    SlotUnavailableError,
)
from app.realtime_provider import (
    OpenAIRealtimeProvider,
    RealtimeProviderError,
    RealtimeProviderNotConfigured,
)

app = FastAPI(
    title="Realtime Voice Agent API",
    version="0.1.0",
    description="Local-first realtime voice agent API with deterministic mock scheduling.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

sessions = InMemorySessionStore()
appointments = AppointmentTool()
mock_provider = MockVoiceProvider(appointments)
realtime_provider = OpenAIRealtimeProvider(
    settings.openai_api_key.get_secret_value() if settings.openai_api_key else None,
    settings.openai_realtime_model,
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


@app.post("/api/v1/sessions/{session_id}/realtime-offer", response_class=Response)
async def connect_realtime(
    session_id: UUID,
    offer_sdp: str = Body(media_type="application/sdp", max_length=100_000),
) -> Response:
    """Exchange a browser SDP offer with OpenAI using the backend-only API key."""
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
        answer_sdp = await realtime_provider.create_answer(offer_sdp)
        active_session = sessions.activate(session_id)
    except RealtimeProviderNotConfigured as error:
        sessions.fail(session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "provider_not_configured",
                "message": "Realtime mode needs OPENAI_API_KEY in the backend environment.",
            },
        ) from error
    except ValueError as error:
        sessions.fail(session_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_sdp_offer", "message": "The WebRTC offer is invalid."},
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
    return Response(
        content=answer_sdp,
        media_type="application/sdp",
        headers={"Cache-Control": "no-store", "X-Session-Status": active_session.status.value},
    )


@app.get("/api/v1/sessions/{session_id}", response_model=SessionResponse)
async def get_session(session_id: UUID) -> SessionResponse:
    """Read session state."""
    try:
        return sessions.get(session_id)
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
        return mock_provider.respond(session_id, payload.text)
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
        return appointments.confirm(session_id, proposal_id, payload.confirmed)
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
        return RealtimeToolResponse(
            name=payload.name,
            result={"slots": [slot.model_dump(mode="json") for slot in available_slots]},
            tool_event=ToolEvent(
                name=payload.name,
                status="completed",
                summary=f"Found {len(available_slots)} available slots",
            ),
        )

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
    return RealtimeToolResponse(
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


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok"}
