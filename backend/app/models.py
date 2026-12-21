"""Relational persistence models for sessions, activity, and mock appointments."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SessionRecord(Base):
    __tablename__ = "voice_sessions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    events: Mapped[list[SessionEventRecord]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class AppointmentSlotRecord(Base):
    __tablename__ = "appointment_slots"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProposalRecord(Base):
    __tablename__ = "booking_proposals"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("voice_sessions.id", ondelete="CASCADE"), index=True
    )
    slot_id: Mapped[str] = mapped_column(String(40), ForeignKey("appointment_slots.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    booking_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), unique=True)
    slot: Mapped[AppointmentSlotRecord] = relationship()


class BookingRecord(Base):
    __tablename__ = "bookings"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    proposal_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("booking_proposals.id", ondelete="RESTRICT"), unique=True
    )
    slot_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("appointment_slots.id", ondelete="RESTRICT"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SessionEventRecord(Base):
    __tablename__ = "session_events"
    __table_args__ = (UniqueConstraint("session_id", "sequence", name="uq_session_event_sequence"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("voice_sessions.id", ondelete="CASCADE"), index=True
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str | None] = mapped_column(String(4000))
    data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    session: Mapped[SessionRecord] = relationship(back_populates="events")
