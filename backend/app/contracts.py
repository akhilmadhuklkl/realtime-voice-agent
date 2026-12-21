"""Versioned API data contracts shared by routes and tests."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SessionMode(StrEnum):
    """Voice implementation selected for a session."""

    MOCK = "mock"
    REALTIME = "realtime"


class SessionStatus(StrEnum):
    """Server-visible lifecycle state for a voice session."""

    CREATED = "created"
    ACTIVE = "active"
    ENDED = "ended"
    FAILED = "failed"


SESSION_TRANSITIONS: dict[SessionStatus, frozenset[SessionStatus]] = {
    SessionStatus.CREATED: frozenset(
        {SessionStatus.ACTIVE, SessionStatus.ENDED, SessionStatus.FAILED}
    ),
    SessionStatus.ACTIVE: frozenset({SessionStatus.ENDED, SessionStatus.FAILED}),
    SessionStatus.ENDED: frozenset(),
    SessionStatus.FAILED: frozenset(),
}


def can_transition_session(current: SessionStatus, target: SessionStatus) -> bool:
    """Return whether a session lifecycle transition is allowed."""
    return target in SESSION_TRANSITIONS[current]


class CreateSessionRequest(BaseModel):
    """Request to initialize a mock or live voice session."""

    model_config = ConfigDict(extra="forbid")

    mode: SessionMode = SessionMode.MOCK


class SessionResponse(BaseModel):
    """Public session state returned by the API."""

    id: UUID
    mode: SessionMode
    status: SessionStatus
    created_at: datetime
    ended_at: datetime | None = None


class SessionEventCreate(BaseModel):
    """Persist one completed transcript or backend tool event."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    event_type: Literal["transcript", "tool", "booking"]
    role: Literal["user", "assistant", "tool", "system"]
    text: str | None = Field(default=None, max_length=4000)
    data: dict[str, Any] = Field(default_factory=dict)


class SessionEventResponse(BaseModel):
    """Persisted, ordered session activity entry."""

    id: UUID
    session_id: UUID
    sequence: int
    event_type: str
    role: str
    text: str | None = None
    data: dict[str, Any]
    occurred_at: datetime


class ErrorDetail(BaseModel):
    """Stable, user-safe error information."""

    code: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9_]+$")
    message: str = Field(min_length=1, max_length=500)
    retryable: bool = False


class ErrorResponse(BaseModel):
    """Consistent API error envelope."""

    error: ErrorDetail
    request_id: UUID


class TurnRequest(BaseModel):
    """Text input used by the deterministic mock voice adapter."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=2000)


class ToolEvent(BaseModel):
    """Visible summary of a backend tool operation."""

    name: str
    status: str
    summary: str


class AppointmentSlot(BaseModel):
    """A mock appointment time that can be proposed for booking."""

    id: str
    starts_at: datetime
    ends_at: datetime


class ProposalStatus(StrEnum):
    """State of an appointment proposal requiring user confirmation."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    DECLINED = "declined"


class AppointmentProposal(BaseModel):
    id: UUID
    session_id: UUID
    slot: AppointmentSlot
    status: ProposalStatus
    booking_id: UUID | None = None


class ConfirmProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmed: bool


class TurnResponse(BaseModel):
    """Deterministic mock response and any visible tool effects."""

    session_id: UUID
    user_text: str
    assistant_text: str
    tool_events: list[ToolEvent] = Field(default_factory=list)
    proposal: AppointmentProposal | None = None


class RealtimeToolRequest(BaseModel):
    """Allowlisted tool call forwarded from the Realtime data channel."""

    model_config = ConfigDict(extra="forbid")

    name: Literal["list_availability", "propose_booking"]
    arguments: dict[str, Any] = Field(default_factory=dict)


class RealtimeToolResponse(BaseModel):
    """Validated result to return to the Realtime model."""

    name: str
    result: dict[str, Any]
    tool_event: ToolEvent
