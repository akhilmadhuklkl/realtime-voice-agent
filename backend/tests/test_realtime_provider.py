import asyncio

import httpx
import pytest

from app.realtime_provider import OpenAIRealtimeProvider, RealtimeProviderNotConfigured


async def _provider_returns_sdp_answer() -> None:
    observed: dict[str, str] = {}

    def respond(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["authorization"] = request.headers.get("authorization", "")
        observed["content_type"] = request.headers.get("content-type", "")
        observed["body"] = request.content.decode("utf-8")
        return httpx.Response(201, text="v=0\r\no=provider 2 2 IN IP4 0.0.0.0\r\n")

    transport = httpx.MockTransport(respond)
    provider = OpenAIRealtimeProvider(
        "server-secret",
        client_factory=lambda: httpx.AsyncClient(transport=transport),
    )

    answer = await provider.create_answer("v=0\r\no=browser 1 1 IN IP4 0.0.0.0\r\n")

    assert answer.startswith("v=0")
    assert observed["url"] == "https://api.openai.com/v1/realtime/calls"
    assert observed["authorization"] == "Bearer server-secret"
    assert "multipart/form-data" in observed["content_type"]
    assert "gpt-realtime-2.1" in observed["body"]
    assert "propose_booking" in observed["body"]


def test_provider_uses_server_credential_and_sends_configured_offer() -> None:
    asyncio.run(_provider_returns_sdp_answer())


async def _provider_without_key_fails_closed() -> None:
    provider = OpenAIRealtimeProvider(None)
    with pytest.raises(RealtimeProviderNotConfigured):
        await provider.create_answer("v=0\r\n")


def test_provider_without_key_does_not_make_a_request() -> None:
    asyncio.run(_provider_without_key_fails_closed())
