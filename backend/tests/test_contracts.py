from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contracts import (
    CreateSessionRequest,
    ErrorDetail,
    ErrorResponse,
    SessionMode,
    SessionResponse,
    SessionStatus,
    can_transition_session,
)


def test_create_session_defaults_to_mock_mode() -> None:
    request = CreateSessionRequest()

    assert request.mode is SessionMode.MOCK


def test_create_session_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        CreateSessionRequest(mode="mock", unexpected=True)


@pytest.mark.parametrize(
    ("current", "target", "allowed"),
    [
        (SessionStatus.CREATED, SessionStatus.ACTIVE, True),
        (SessionStatus.CREATED, SessionStatus.ENDED, True),
        (SessionStatus.CREATED, SessionStatus.FAILED, True),
        (SessionStatus.ACTIVE, SessionStatus.ENDED, True),
        (SessionStatus.ACTIVE, SessionStatus.FAILED, True),
        (SessionStatus.ACTIVE, SessionStatus.CREATED, False),
        (SessionStatus.ENDED, SessionStatus.ACTIVE, False),
        (SessionStatus.FAILED, SessionStatus.ACTIVE, False),
    ],
)
def test_session_transition_rules(
    current: SessionStatus, target: SessionStatus, allowed: bool
) -> None:
    assert can_transition_session(current, target) is allowed


def test_session_response_has_explicit_lifecycle_fields() -> None:
    now = datetime.now(UTC)
    response = SessionResponse(
        id=uuid4(), mode=SessionMode.MOCK, status=SessionStatus.CREATED, created_at=now
    )

    assert response.ended_at is None
    assert response.created_at == now


def test_error_contract_rejects_unstable_code_format() -> None:
    with pytest.raises(ValidationError):
        ErrorDetail(code="Session Failed", message="Try again")

    error = ErrorResponse(
        error=ErrorDetail(code="session_failed", message="Try again", retryable=True),
        request_id=uuid4(),
    )
    assert error.error.retryable is True
