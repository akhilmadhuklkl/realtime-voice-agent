import asyncio
from types import SimpleNamespace

import pytest

from app.realtime_provider import (
    GeminiRealtimeProvider,
    RealtimeProviderNotConfigured,
)


async def _provider_mints_one_use_token() -> None:
    observed: dict[str, object] = {}

    class TokenClient:
        def __init__(self, **kwargs: object) -> None:
            observed["client"] = kwargs
            self.aio = SimpleNamespace(auth_tokens=self)

        async def create(self, *, config: object) -> SimpleNamespace:
            observed["config"] = config
            return SimpleNamespace(name="auth_tokens/temporary-secret")

    provider = GeminiRealtimeProvider("server-secret", client_factory=TokenClient)
    token = await provider.create_ephemeral_token()

    assert token == "auth_tokens/temporary-secret"
    assert observed["client"] == {
        "api_key": "server-secret",
        "http_options": {"api_version": "v1alpha"},
    }
    config = observed["config"]
    assert config.uses == 1
    assert config.live_connect_constraints.model == "models/gemini-4-live"
    assert config.live_connect_constraints.config.response_modalities == ["AUDIO"]
    assert config.live_connect_constraints.config.tools[0].function_declarations[1].name == (
        "propose_booking"
    )


def test_provider_mints_locked_one_use_ephemeral_token() -> None:
    asyncio.run(_provider_mints_one_use_token())


async def _provider_without_key_fails_closed() -> None:
    provider = GeminiRealtimeProvider(None)
    with pytest.raises(RealtimeProviderNotConfigured):
        await provider.create_ephemeral_token()


def test_provider_without_key_does_not_make_a_request() -> None:
    asyncio.run(_provider_without_key_fails_closed())
