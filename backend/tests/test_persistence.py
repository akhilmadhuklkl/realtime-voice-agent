import os
from datetime import UTC, datetime

from sqlalchemy.pool import StaticPool

from app.contracts import SessionMode
from app.database import Base, create_session_factory
from app.repositories import DatabaseAppointmentTool, DatabaseSessionStore


def make_repositories() -> tuple[DatabaseSessionStore, DatabaseAppointmentTool]:
    factory = create_session_factory(
        "sqlite+pysqlite:///:memory:",
        engine_options={"connect_args": {"check_same_thread": False}, "poolclass": StaticPool},
    )
    Base.metadata.create_all(factory.kw["bind"])
    return DatabaseSessionStore(factory), DatabaseAppointmentTool(
        factory, clock=lambda: datetime(2026, 12, 21, tzinfo=UTC)
    )


def test_session_and_ordered_events_survive_repository_recreation() -> None:
    sessions, _ = make_repositories()
    created = sessions.create(SessionMode.MOCK)
    sessions.record_event(created.id, "transcript", "user", "Find a time")
    sessions.record_event(created.id, "transcript", "assistant", "Here are options")

    reopened = DatabaseSessionStore(sessions._factory)
    assert reopened.get(created.id) == created
    assert [event["sequence"] for event in reopened.events(created.id)] == [1, 2]
    assert reopened.events(created.id)[0]["text"] == "Find a time"


def test_booking_confirmation_is_persistent_and_enforces_unique_slot() -> None:
    sessions, appointments = make_repositories()
    session = sessions.create()
    slot_id = appointments.available()[0].id
    first = appointments.propose(session.id, slot_id)
    second = appointments.propose(session.id, slot_id)

    confirmed = appointments.confirm(session.id, first.id, True)
    assert appointments.confirm(session.id, first.id, True) == confirmed
    assert confirmed.booking_id is not None
    assert slot_id not in {slot.id for slot in appointments.available()}

    import pytest

    from app.mock_services import SlotUnavailableError

    with pytest.raises(SlotUnavailableError):
        appointments.confirm(session.id, second.id, True)


def test_postgres_repository_roundtrip_when_database_url_is_provided() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        import pytest

        pytest.skip("TEST_DATABASE_URL is set by the PostgreSQL CI service")

    sessions, appointments = _make_repositories_for_url(database_url)
    session = sessions.create()
    sessions.record_event(session.id, "transcript", "user", "Please find a slot")
    assert sessions.events(session.id)[0]["text"] == "Please find a slot"

    slot_id = appointments.available()[0].id
    proposal = appointments.propose(session.id, slot_id)
    confirmed = appointments.confirm(session.id, proposal.id, True)
    assert confirmed.status.value == "confirmed"
    assert confirmed.booking_id is not None


def _make_repositories_for_url(
    database_url: str,
) -> tuple[DatabaseSessionStore, DatabaseAppointmentTool]:
    factory = create_session_factory(database_url)
    return DatabaseSessionStore(factory), DatabaseAppointmentTool(factory)
