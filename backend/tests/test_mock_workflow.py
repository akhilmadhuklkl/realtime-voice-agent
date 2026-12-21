import asyncio

import httpx
import pytest

import app.main as main_module
from app.main import app
from app.mock_services import AppointmentTool, InMemorySessionStore, MockVoiceProvider


@pytest.fixture(autouse=True)
def reset_mock_services(monkeypatch: pytest.MonkeyPatch) -> None:
    appointment_tool = AppointmentTool()
    monkeypatch.setattr(main_module, "sessions", InMemorySessionStore())
    monkeypatch.setattr(main_module, "appointments", appointment_tool)
    monkeypatch.setattr(main_module, "mock_provider", MockVoiceProvider(appointment_tool))


async def _run_booking_flow() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        created = await client.post(
            "/api/v1/sessions",
            json={"mode": "mock"},
            headers={"Origin": "http://localhost:3000"},
        )
        assert created.status_code == 201
        assert created.headers["access-control-allow-origin"] == "http://localhost:3000"
        session = created.json()
        assert session["status"] == "active"

        session_id = session["id"]
        availability_turn = await client.post(
            f"/api/v1/sessions/{session_id}/turns", json={"text": "Check availability"}
        )
        assert availability_turn.status_code == 200
        assert availability_turn.json()["tool_events"][0]["name"] == "list_availability"
        slots_response = await client.get(
            f"/api/v1/sessions/{session_id}/appointments/availability"
        )
        assert slots_response.status_code == 200
        slot = slots_response.json()[0]

        turn = await client.post(
            f"/api/v1/sessions/{session_id}/turns",
            json={"text": f"Please book {slot['id']}"},
        )
        assert turn.status_code == 200
        proposal = turn.json()["proposal"]
        assert proposal["status"] == "pending"
        assert proposal["booking_id"] is None

        duplicate_turn = await client.post(
            f"/api/v1/sessions/{session_id}/turns",
            json={"text": f"Reserve {slot['id']}"},
        )
        duplicate_proposal = duplicate_turn.json()["proposal"]

        still_available = await client.get(
            f"/api/v1/sessions/{session_id}/appointments/availability"
        )
        assert slot["id"] in {item["id"] for item in still_available.json()}

        confirmed = await client.post(
            f"/api/v1/sessions/{session_id}/proposals/{proposal['id']}/confirm",
            json={"confirmed": True},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["status"] == "confirmed"
        assert confirmed.json()["booking_id"] is not None

        repeated_confirmation = await client.post(
            f"/api/v1/sessions/{session_id}/proposals/{proposal['id']}/confirm",
            json={"confirmed": True},
        )
        assert repeated_confirmation.json() == confirmed.json()

        conflicting_confirmation = await client.post(
            f"/api/v1/sessions/{session_id}/proposals/{duplicate_proposal['id']}/confirm",
            json={"confirmed": True},
        )
        assert conflicting_confirmation.status_code == 409
        assert conflicting_confirmation.json()["error"]["code"] == "slot_unavailable"

        no_longer_available = await client.get(
            f"/api/v1/sessions/{session_id}/appointments/availability"
        )
        assert slot["id"] not in {item["id"] for item in no_longer_available.json()}

        other_slot = slots_response.json()[1]
        decline_turn = await client.post(
            f"/api/v1/sessions/{session_id}/turns",
            json={"text": f"Book {other_slot['id']}"},
        )
        decline_proposal = decline_turn.json()["proposal"]
        declined = await client.post(
            f"/api/v1/sessions/{session_id}/proposals/{decline_proposal['id']}/confirm",
            json={"confirmed": False},
        )
        assert declined.json()["status"] == "declined"
        after_decline = await client.get(f"/api/v1/sessions/{session_id}/appointments/availability")
        assert other_slot["id"] in {item["id"] for item in after_decline.json()}

        ended = await client.delete(f"/api/v1/sessions/{session_id}")
        repeated_end = await client.delete(f"/api/v1/sessions/{session_id}")
        assert ended.json()["status"] == "ended"
        assert repeated_end.json() == ended.json()

        rejected_turn = await client.post(
            f"/api/v1/sessions/{session_id}/turns", json={"text": "check availability"}
        )
        assert rejected_turn.status_code == 409
        assert rejected_turn.json()["error"]["code"] == "session_not_active"


def test_mock_session_booking_requires_explicit_confirmation() -> None:
    asyncio.run(_run_booking_flow())


async def _test_unsupported_realtime_mode() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/api/v1/sessions", json={"mode": "realtime"})

    assert response.status_code == 501
    assert response.json()["error"]["code"] == "adapter_unavailable"
    assert "request_id" in response.json()


def test_realtime_mode_returns_contract_error_while_adapter_is_deferred() -> None:
    asyncio.run(_test_unsupported_realtime_mode())
