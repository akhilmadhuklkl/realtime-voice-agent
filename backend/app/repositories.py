"""Database-backed session, event, and appointment repositories."""

from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.contracts import (
    AppointmentProposal,
    AppointmentSlot,
    ProposalStatus,
    SessionMode,
    SessionResponse,
    SessionStatus,
)
from app.mock_services import (
    ProposalNotFoundError,
    SessionInactiveError,
    SessionNotFoundError,
    SlotUnavailableError,
)
from app.models import (
    AppointmentSlotRecord,
    BookingRecord,
    ProposalRecord,
    SessionEventRecord,
    SessionRecord,
)


def _as_session(record: SessionRecord) -> SessionResponse:
    return SessionResponse(
        id=record.id,
        mode=SessionMode(record.mode),
        status=SessionStatus(record.status),
        created_at=record.created_at,
        ended_at=record.ended_at,
    )


def _as_slot(record: AppointmentSlotRecord) -> AppointmentSlot:
    return AppointmentSlot(id=record.id, starts_at=record.starts_at, ends_at=record.ends_at)


def _as_proposal(record: ProposalRecord) -> AppointmentProposal:
    return AppointmentProposal(
        id=record.id,
        session_id=record.session_id,
        slot=_as_slot(record.slot),
        status=ProposalStatus(record.status),
        booking_id=record.booking_id,
    )


class DatabaseSessionStore:
    """SQLAlchemy implementation of the session and event store contract."""

    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def create(self, mode: SessionMode = SessionMode.MOCK) -> SessionResponse:
        record = SessionRecord(
            id=uuid4(),
            mode=mode.value,
            status=(
                SessionStatus.ACTIVE if mode is SessionMode.MOCK else SessionStatus.CREATED
            ).value,
            created_at=datetime.now(UTC),
        )
        with self._factory() as db:
            db.add(record)
            db.commit()
            db.refresh(record)
            return _as_session(record)

    def get(self, session_id: UUID) -> SessionResponse:
        with self._factory() as db:
            record = db.get(SessionRecord, session_id)
            if record is None:
                raise SessionNotFoundError
            return _as_session(record)

    def list(self, limit: int = 50) -> list[SessionResponse]:
        with self._factory() as db:
            records = db.scalars(
                select(SessionRecord).order_by(SessionRecord.created_at.desc()).limit(limit)
            ).all()
            return [_as_session(record) for record in records]

    def end(self, session_id: UUID) -> SessionResponse:
        with self._factory() as db:
            record = db.get(SessionRecord, session_id)
            if record is None:
                raise SessionNotFoundError
            if record.status not in {SessionStatus.ENDED.value, SessionStatus.FAILED.value}:
                record.status = SessionStatus.ENDED.value
                record.ended_at = datetime.now(UTC)
                db.commit()
                db.refresh(record)
            return _as_session(record)

    def require_active(self, session_id: UUID) -> SessionResponse:
        session = self.get(session_id)
        if session.status is not SessionStatus.ACTIVE:
            raise SessionInactiveError
        return session

    def activate(self, session_id: UUID) -> SessionResponse:
        with self._factory() as db:
            record = db.get(SessionRecord, session_id)
            if record is None:
                raise SessionNotFoundError
            if record.status == SessionStatus.ACTIVE.value:
                return _as_session(record)
            if record.status != SessionStatus.CREATED.value:
                raise SessionInactiveError
            record.status = SessionStatus.ACTIVE.value
            db.commit()
            db.refresh(record)
            return _as_session(record)

    def fail(self, session_id: UUID) -> SessionResponse:
        with self._factory() as db:
            record = db.get(SessionRecord, session_id)
            if record is None:
                raise SessionNotFoundError
            if record.status not in {SessionStatus.ENDED.value, SessionStatus.FAILED.value}:
                record.status = SessionStatus.FAILED.value
                db.commit()
                db.refresh(record)
            return _as_session(record)

    def record_event(
        self,
        session_id: UUID,
        event_type: str,
        role: str,
        text: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._factory() as db:
            session_record = db.scalar(
                select(SessionRecord).where(SessionRecord.id == session_id).with_for_update()
            )
            if session_record is None:
                raise SessionNotFoundError
            previous = db.scalar(
                select(func.max(SessionEventRecord.sequence)).where(
                    SessionEventRecord.session_id == session_id
                )
            )
            record = SessionEventRecord(
                id=uuid4(),
                session_id=session_id,
                sequence=(previous or 0) + 1,
                event_type=event_type,
                role=role,
                text=text,
                data=data or {},
                occurred_at=datetime.now(UTC),
            )
            db.add(record)
            db.commit()
            return self._event_dict(record)

    def events(self, session_id: UUID) -> list[dict[str, Any]]:
        with self._factory() as db:
            if db.get(SessionRecord, session_id) is None:
                raise SessionNotFoundError
            records = db.scalars(
                select(SessionEventRecord)
                .where(SessionEventRecord.session_id == session_id)
                .order_by(SessionEventRecord.sequence)
            ).all()
            return [self._event_dict(record) for record in records]

    @staticmethod
    def _event_dict(record: SessionEventRecord) -> dict[str, Any]:
        return {
            "id": record.id,
            "session_id": record.session_id,
            "sequence": record.sequence,
            "event_type": record.event_type,
            "role": record.role,
            "text": record.text,
            "data": record.data,
            "occurred_at": record.occurred_at,
        }


class DatabaseAppointmentTool:
    """Persistent mock availability, proposal, and booking policy."""

    def __init__(
        self,
        factory: sessionmaker[Session],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._factory = factory
        self._clock = clock or (lambda: datetime.now(UTC))

    def _ensure_slots(self, db: Session) -> None:
        if db.scalar(select(AppointmentSlotRecord.id).limit(1)) is not None:
            return
        now = self._clock()
        current_day = now.date()
        business_days = 0
        offset = 1
        while business_days < 5:
            slot_day = current_day + timedelta(days=offset)
            offset += 1
            if slot_day.weekday() >= 5:
                continue
            business_days += 1
            for hour in (9, 13, 16):
                starts_at = datetime.combine(slot_day, time(hour), tzinfo=UTC)
                db.add(
                    AppointmentSlotRecord(
                        id=f"{slot_day.isoformat()}-{hour:02d}00",
                        starts_at=starts_at,
                        ends_at=starts_at + timedelta(minutes=30),
                    )
                )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.scalar(select(AppointmentSlotRecord.id).limit(1)) is None:
                raise

    def available(self) -> list[AppointmentSlot]:
        with self._factory() as db:
            self._ensure_slots(db)
            query = (
                select(AppointmentSlotRecord)
                .where(
                    ~select(BookingRecord.id)
                    .where(BookingRecord.slot_id == AppointmentSlotRecord.id)
                    .exists()
                )
                .order_by(AppointmentSlotRecord.starts_at)
            )
            return [_as_slot(record) for record in db.scalars(query).all()]

    def slot_ids(self) -> tuple[str, ...]:
        with self._factory() as db:
            self._ensure_slots(db)
            return tuple(db.scalars(select(AppointmentSlotRecord.id)).all())

    def propose(self, session_id: UUID, slot_id: str) -> AppointmentProposal:
        with self._factory() as db:
            self._ensure_slots(db)
            slot = db.get(AppointmentSlotRecord, slot_id)
            booked = db.scalar(select(BookingRecord.id).where(BookingRecord.slot_id == slot_id))
            if slot is None or booked is not None:
                raise SlotUnavailableError
            record = ProposalRecord(
                id=uuid4(),
                session_id=session_id,
                slot_id=slot_id,
                status=ProposalStatus.PENDING.value,
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            return _as_proposal(record)

    def confirm(self, session_id: UUID, proposal_id: UUID, confirmed: bool) -> AppointmentProposal:
        with self._factory() as db:
            record = db.scalar(
                select(ProposalRecord)
                .where(ProposalRecord.id == proposal_id)
                .with_for_update()
            )
            if record is None or record.session_id != session_id:
                raise ProposalNotFoundError
            if record.status != ProposalStatus.PENDING.value:
                return _as_proposal(record)
            if not confirmed:
                record.status = ProposalStatus.DECLINED.value
                db.commit()
                db.refresh(record)
                return _as_proposal(record)

            booking_id = uuid4()
            db.add(
                BookingRecord(
                    id=booking_id,
                    proposal_id=record.id,
                    slot_id=record.slot_id,
                    created_at=datetime.now(UTC),
                )
            )
            record.booking_id = booking_id
            record.status = ProposalStatus.CONFIRMED.value
            try:
                db.commit()
            except IntegrityError as error:
                db.rollback()
                raise SlotUnavailableError from error
            db.refresh(record)
            return _as_proposal(record)
