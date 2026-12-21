"""Google Gemini Live API ephemeral-token adapter."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from google import genai
from google.genai import types


class RealtimeProviderError(Exception):
    """Raised when the provider cannot initialize a realtime call."""


class RealtimeProviderNotConfigured(RealtimeProviderError):
    """Raised when the server-side Gemini API key is unavailable."""


class GeminiRealtimeProvider:
    """Mint short-lived, single-use browser credentials for Gemini Live."""

    def __init__(
        self,
        api_key: str | None,
        model: str = "gemini-4-live",
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else ""
        self._model = model
        self._client_factory = client_factory or genai.Client

    @staticmethod
    def _live_config() -> types.LiveConnectConfig:
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            system_instruction=(
                "You are a warm, concise appointment scheduling assistant. Use the provided "
                "availability and proposal tools for schedule data. Never claim a booking is "
                "complete before the user confirms the exact proposal in the app. Do not treat "
                "spoken agreement as sufficient confirmation. Explain that the app will ask for "
                "a separate confirmation."
            ),
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name="list_availability",
                            description="Check currently available mock appointment times.",
                            parameters=types.Schema(type="OBJECT", properties={}),
                        ),
                        types.FunctionDeclaration(
                            name="propose_booking",
                            description=(
                                "Prepare a booking proposal for one available slot. "
                                "This does not book it."
                            ),
                            parameters=types.Schema(
                                type="OBJECT",
                                properties={"slot_id": types.Schema(type="STRING")},
                                required=["slot_id"],
                            ),
                        ),
                    ]
                )
            ],
        )

    async def create_ephemeral_token(self) -> str:
        """Return one opaque short-lived token. The permanent key stays server-side."""
        if not self._api_key:
            raise RealtimeProviderNotConfigured
        client = None
        try:
            client = self._client_factory(
                api_key=self._api_key,
                http_options={"api_version": "v1alpha"},
            )
            token = await client.aio.auth_tokens.create(
                config=types.CreateAuthTokenConfig(
                    uses=1,
                    expire_time=datetime.now(UTC) + timedelta(minutes=10),
                    new_session_expire_time=datetime.now(UTC) + timedelta(minutes=1),
                    live_connect_constraints=types.LiveConnectConstraints(
                        model=f"models/{self._model}", config=self._live_config()
                    ),
                )
            )
        except Exception as error:
            raise RealtimeProviderError("Gemini could not issue a session token") from error
        finally:
            if client is not None:
                close_client = getattr(client.aio, "aclose", None)
                if close_client is not None:
                    await close_client()
        if not token.name:
            raise RealtimeProviderError("Gemini returned an empty session token")
        return token.name
