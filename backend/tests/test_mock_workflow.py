import asyncio

import httpx
import pytest

import app.main as main_module
from app.main import app
from app.mock_services import AppointmentTool, InMemorySessionStore, MockVoiceProvider
from app.realtime_provider import OpenAIRealtimeProvider


@pytest.fixture(autouse=True)
def reset_mock_services(monkeypatch: pytest.MonkeyPatch) -> None:
    appointment_tool = AppointmentTool()
    monkeypatch.setattr(main_module, "sessions", InMemorySessionStore())
    monkeypatch.setattr(main_module, "appointments", appointment_tool)
    monkeypatch.setattr(main_module, "mock_provider", MockVoiceProvider(appointment_tool))
    monkeypatch.setattr(main_module, "realtime_provider", OpenAIRealtimeProvider(None))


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


async def _test_realtime_mode_requires_backend_api_key() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        preflight = await client.options(
            "/api/v1/sessions/test/realtime-offer",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "http://localhost:3000"
        created = await client.post("/api/v1/sessions", json={"mode": "realtime"})
        assert created.status_code == 201
        assert created.json()["status"] == "created"
        session_id = created.json()["id"]
        response = await client.post(
            f"/api/v1/sessions/{session_id}/realtime-offer",
            content="v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\n",
            headers={"Content-Type": "application/sdp"},
        )
        session = await client.get(f"/api/v1/sessions/{session_id}")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_not_configured"
    assert "request_id" in response.json()
    assert session.json()["status"] == "failed"


def test_realtime_mode_requires_backend_api_key() -> None:
    asyncio.run(_test_realtime_mode_requires_backend_api_key())


async def _test_realtime_call_and_backend_tool_boundary() -> None:
    class ProviderStub:
        async def create_answer(self, _offer: str) -> str:
            return "v=0\r\no=provider 1 1 IN IP4 0.0.0.0\r\n"

    main_module.realtime_provider = ProviderStub()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        created = await client.post("/api/v1/sessions", json={"mode": "realtime"})
        session_id = created.json()["id"]
        connected = await client.post(
            f"/api/v1/sessions/{session_id}/realtime-offer",
            content="v=0\r\no=browser 1 1 IN IP4 0.0.0.0\r\n",
            headers={"Content-Type": "application/sdp"},
        )
        assert connected.status_code == 200
        assert connected.headers["content-type"].startswith("application/sdp")
        assert "server-secret" not in connected.text
        slots_result = await client.post(
            f"/api/v1/sessions/{session_id}/tools",
            json={"name": "list_availability", "arguments": {}},
        )
        assert slots_result.status_code == 200
        slot = slots_result.json()["result"]["slots"][0]
        proposal_result = await client.post(
            f"/api/v1/sessions/{session_id}/tools",
            json={"name": "propose_booking", "arguments": {"slot_id": slot["id"]}},
        )

    assert proposal_result.status_code == 200
    assert proposal_result.json()["result"]["confirmation_required"] is True
    assert proposal_result.json()["result"]["proposal"]["status"] == "pending"


def test_realtime_call_uses_backend_tools_and_keeps_booking_pending() -> None:
    asyncio.run(_test_realtime_call_and_backend_tool_boundary())
