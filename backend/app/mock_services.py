"""Deterministic in-memory services for local mock sessions."""

from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

from app.contracts import (
    AppointmentProposal,
    AppointmentSlot,
    ProposalStatus,
    SessionMode,
    SessionResponse,
    SessionStatus,
    ToolEvent,
    TurnResponse,
)


class SessionNotFoundError(Exception):
    """Raised when a session ID is unknown to the local session store."""


class SessionInactiveError(Exception):
    """Raised when an operation requires an active session."""


class SlotUnavailableError(Exception):
    """Raised when an appointment slot cannot be selected or booked."""


class ProposalNotFoundError(Exception):
    """Raised when a proposal does not belong to the requested session."""


class InMemorySessionStore:
    """Process-local session state, replaceable by persistence in a later task."""

    def __init__(self) -> None:
        self._sessions: dict[UUID, SessionResponse] = {}
        self._events: dict[UUID, list[dict[str, object]]] = {}

    def create(self, mode: SessionMode = SessionMode.MOCK) -> SessionResponse:
        session = SessionResponse(
            id=uuid4(),
            mode=mode,
            status=SessionStatus.ACTIVE if mode is SessionMode.MOCK else SessionStatus.CREATED,
            created_at=datetime.now(UTC),
        )
        self._sessions[session.id] = session
        self._events[session.id] = []
        return session

    def list(self, limit: int = 50) -> list[SessionResponse]:
        return sorted(self._sessions.values(), key=lambda item: item.created_at, reverse=True)[
            :limit
        ]

    def get(self, session_id: UUID) -> SessionResponse:
        try:
            return self._sessions[session_id]
        except KeyError as error:
            raise SessionNotFoundError from error

    def end(self, session_id: UUID) -> SessionResponse:
        session = self.get(session_id)
        if session.status is SessionStatus.ENDED:
            return session
        if session.status is SessionStatus.FAILED:
            return session
        ended = session.model_copy(
            update={"status": SessionStatus.ENDED, "ended_at": datetime.now(UTC)}
        )
        self._sessions[session_id] = ended
        return ended

    def require_active(self, session_id: UUID) -> SessionResponse:
        session = self.get(session_id)
        if session.status is not SessionStatus.ACTIVE:
            raise SessionInactiveError
        return session

    def activate(self, session_id: UUID) -> SessionResponse:
        session = self.get(session_id)
        if session.status is SessionStatus.ACTIVE:
            return session
        if session.status is not SessionStatus.CREATED:
            raise SessionInactiveError
        active = session.model_copy(update={"status": SessionStatus.ACTIVE})
        self._sessions[session_id] = active
        return active

    def fail(self, session_id: UUID) -> SessionResponse:
        session = self.get(session_id)
        if session.status in {SessionStatus.ENDED, SessionStatus.FAILED}:
            return session
        failed = session.model_copy(update={"status": SessionStatus.FAILED})
        self._sessions[session_id] = failed
        return failed

    def record_event(
        self,
        session_id: UUID,
        event_type: str,
        role: str,
        text: str | None = None,
        data: dict[str, object] | None = None,
    ) -> dict[str, object]:
        self.get(session_id)
        event = {
            "id": uuid4(),
            "session_id": session_id,
            "sequence": len(self._events[session_id]) + 1,
            "event_type": event_type,
            "role": role,
            "text": text,
            "data": data or {},
            "occurred_at": datetime.now(UTC),
        }
        self._events[session_id].append(event)
        return event

    def events(self, session_id: UUID) -> list[dict[str, object]]:
        self.get(session_id)
        return list(self._events[session_id])


class AppointmentTool:
    """Mock appointment availability and explicit-confirmation booking policy."""

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))
        self._slots = self._make_slots(self._clock())
        self._proposals: dict[UUID, AppointmentProposal] = {}
        self._booked_slots: dict[str, UUID] = {}

    @staticmethod
    def _make_slots(now: datetime) -> dict[str, AppointmentSlot]:
        slots: dict[str, AppointmentSlot] = {}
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
                slot_id = f"{slot_day.isoformat()}-{hour:02d}00"
                slots[slot_id] = AppointmentSlot(
                    id=slot_id, starts_at=starts_at, ends_at=starts_at + timedelta(minutes=30)
                )
        return slots

    def available(self) -> list[AppointmentSlot]:
        return [slot for slot_id, slot in self._slots.items() if slot_id not in self._booked_slots]

    def slot_ids(self) -> tuple[str, ...]:
        return tuple(self._slots)

    def propose(self, session_id: UUID, slot_id: str) -> AppointmentProposal:
        slot = self._slots.get(slot_id)
        if slot is None or slot_id in self._booked_slots:
            raise SlotUnavailableError
        proposal = AppointmentProposal(
            id=uuid4(),
            session_id=session_id,
            slot=slot,
            status=ProposalStatus.PENDING,
        )
        self._proposals[proposal.id] = proposal
        return proposal

    def confirm(self, session_id: UUID, proposal_id: UUID, confirmed: bool) -> AppointmentProposal:
        proposal = self._proposals.get(proposal_id)
        if proposal is None or proposal.session_id != session_id:
            raise ProposalNotFoundError
        if proposal.status is not ProposalStatus.PENDING:
            return proposal
        if not confirmed:
            declined = proposal.model_copy(update={"status": ProposalStatus.DECLINED})
            self._proposals[proposal_id] = declined
            return declined
        slot_id = proposal.slot.id
        if slot_id in self._booked_slots:
            raise SlotUnavailableError
        booking_id = uuid4()
        booked = proposal.model_copy(
            update={"status": ProposalStatus.CONFIRMED, "booking_id": booking_id}
        )
        self._booked_slots[slot_id] = booking_id
        self._proposals[proposal_id] = booked
        return booked


class MockVoiceProvider:
    """Rule-based voice stand-in that emits repeatable appointment tool calls."""

    def __init__(self, appointment_tool: AppointmentTool) -> None:
        self._appointment_tool = appointment_tool

    def respond(self, session_id: UUID, text: str) -> TurnResponse:
        normalized = text.casefold().strip()
        if "availability" in normalized or "available" in normalized or "free slot" in normalized:
            slots = self._appointment_tool.available()
            sample = ", ".join(f"{slot.id} ({slot.starts_at.isoformat()})" for slot in slots[:5])
            assistant_text = (
                f"I found {len(slots)} mock appointment slots. The first options are {sample}. "
                "Tell me the slot ID you want and I will prepare it for your confirmation."
            )
            event = ToolEvent(
                name="list_availability", status="completed", summary=f"Found {len(slots)} slots"
            )
            return TurnResponse(
                session_id=session_id,
                user_text=text,
                assistant_text=assistant_text,
                tool_events=[event],
            )

        requested_slot = next(
            (slot_id for slot_id in self._appointment_tool.slot_ids() if slot_id in normalized),
            None,
        )
        if requested_slot is not None and any(
            word in normalized for word in ("book", "reserve", "schedule")
        ):
            proposal = self._appointment_tool.propose(session_id, requested_slot)
            event = ToolEvent(
                name="propose_booking",
                status="awaiting_confirmation",
                summary="Booking proposal created",
            )
            assistant_text = (
                f"I can book {proposal.slot.starts_at.isoformat()} for 30 minutes. "
                "Please review the proposal and explicitly confirm it to complete the booking."
            )
            return TurnResponse(
                session_id=session_id,
                user_text=text,
                assistant_text=assistant_text,
                tool_events=[event],
                proposal=proposal,
            )

        return TurnResponse(
            session_id=session_id,
            user_text=text,
            assistant_text=(
                "I can check appointment availability or prepare a booking proposal. "
                "A booking is never created until you confirm its exact proposal."
            ),
        )
