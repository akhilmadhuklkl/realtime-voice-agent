"""Versioned API data contracts shared by routes and tests."""

from datetime import datetime
from enum import StrEnum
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


class ErrorDetail(BaseModel):
    """Stable, user-safe error information."""

    code: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9_]+$")
    message: str = Field(min_length=1, max_length=500)
    retryable: bool = False


class ErrorResponse(BaseModel):
    """Consistent API error envelope."""

    error: ErrorDetail
    request_id: UUID
