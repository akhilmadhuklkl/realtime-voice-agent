"""Initial session, event, and appointment persistence."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261221_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "voice_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_voice_sessions_status", "voice_sessions", ["status"])
    op.create_table(
        "appointment_slots",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_appointment_slots_starts_at", "appointment_slots", ["starts_at"])
    op.create_table(
        "booking_proposals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("voice_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slot_id", sa.String(40), sa.ForeignKey("appointment_slots.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("booking_id", sa.Uuid(), unique=True),
    )
    op.create_index("ix_booking_proposals_session_id", "booking_proposals", ["session_id"])
    op.create_index("ix_booking_proposals_slot_id", "booking_proposals", ["slot_id"])
    op.create_index("ix_booking_proposals_status", "booking_proposals", ["status"])
    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "proposal_id",
            sa.Uuid(),
            sa.ForeignKey("booking_proposals.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "slot_id",
            sa.String(40),
            sa.ForeignKey("appointment_slots.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "session_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("voice_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("text", sa.String(4000)),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "sequence", name="uq_session_event_sequence"),
    )
    op.create_index("ix_session_events_session_id", "session_events", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_session_events_session_id", table_name="session_events")
    op.drop_table("session_events")
    op.drop_table("bookings")
    op.drop_index("ix_booking_proposals_status", table_name="booking_proposals")
    op.drop_index("ix_booking_proposals_slot_id", table_name="booking_proposals")
    op.drop_index("ix_booking_proposals_session_id", table_name="booking_proposals")
    op.drop_table("booking_proposals")
    op.drop_index("ix_appointment_slots_starts_at", table_name="appointment_slots")
    op.drop_table("appointment_slots")
    op.drop_index("ix_voice_sessions_status", table_name="voice_sessions")
    op.drop_table("voice_sessions")
