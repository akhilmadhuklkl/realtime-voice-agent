"""OpenAI Realtime unified WebRTC signaling adapter."""

import json
from collections.abc import Callable

import httpx


class RealtimeProviderError(Exception):
    """Raised when the provider cannot initialize a realtime call."""


class RealtimeProviderNotConfigured(RealtimeProviderError):
    """Raised when a server-side OpenAI API key is unavailable."""


class OpenAIRealtimeProvider:
    """Create WebRTC call answers without exposing the standard API key."""

    def __init__(
        self,
        api_key: str | None,
        model: str = "gpt-realtime-2.1",
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else ""
        self._model = model
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=httpx.Timeout(25.0))
        )

    def _session_config(self) -> dict[str, object]:
        return {
            "type": "realtime",
            "model": self._model,
            "instructions": (
                "You are a warm, concise appointment scheduling assistant. Use the provided "
                "availability and proposal tools for schedule data. Never claim a booking is "
                "complete before the user confirms the exact proposal in the app. Do not treat "
                "spoken agreement as sufficient confirmation. Explain that the app will ask for "
                "a separate confirmation."
            ),
            "audio": {
                "input": {
                    "turn_detection": {"type": "server_vad"},
                    "transcription": {"model": "gpt-live-transcribe"},
                },
                "output": {"voice": "marin"},
            },
            "tools": [
                {
                    "type": "function",
                    "name": "list_availability",
                    "description": "Check currently available mock appointment times.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                },
                {
                    "type": "function",
                    "name": "propose_booking",
                    "description": (
                        "Prepare a booking proposal for one available slot. This does not book it."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {"slot_id": {"type": "string"}},
                        "required": ["slot_id"],
                        "additionalProperties": False,
                    },
                },
            ],
            "tool_choice": "auto",
        }

    async def create_answer(self, offer_sdp: str) -> str:
        """Send the browser SDP offer to OpenAI and return its SDP answer."""
        if not self._api_key:
            raise RealtimeProviderNotConfigured
        if not offer_sdp.strip() or len(offer_sdp) > 100_000:
            raise ValueError("The SDP offer is empty or too large")

        headers = {"Authorization": f"Bearer {self._api_key}"}
        form_fields = {
            "sdp": (None, offer_sdp),
            "session": (None, json.dumps(self._session_config())),
        }
        try:
            async with self._client_factory() as client:
                response = await client.post(
                    "https://api.openai.com/v1/realtime/calls",
                    headers=headers,
                    files=form_fields,
                )
        except httpx.TimeoutException as error:
            raise RealtimeProviderError("Realtime provider timed out") from error
        except httpx.RequestError as error:
            raise RealtimeProviderError("Realtime provider could not be reached") from error

        if not response.is_success or not response.text.strip():
            raise RealtimeProviderError("Realtime provider rejected session initialization")
        return response.text
