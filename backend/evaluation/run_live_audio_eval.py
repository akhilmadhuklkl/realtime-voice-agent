"""Run a small labeled audio benchmark against the configured Gemini Live model."""

import argparse
import asyncio
import json
import wave
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from time import perf_counter
from typing import Any

from google import genai
from google.genai import types

from app.config import settings
from evaluation.audio_metrics import edit_distance, normalize_text

EVALUATION_ROOT = Path(__file__).resolve().parent
CHUNK_BYTES = 3200  # 100 ms of mono PCM16 at 16 kHz.


def read_pcm16_mono(path: Path) -> tuple[bytes, float]:
    with wave.open(str(path), "rb") as audio:
        if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or audio.getframerate() != 16000:
            raise ValueError(f"{path.name} must be 16 kHz, mono, PCM16 WAV")
        duration = audio.getnframes() / audio.getframerate()
        return audio.readframes(audio.getnframes()), duration


async def transcribe_clip(client: genai.Client, model: str, audio_bytes: bytes) -> dict[str, Any]:
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        input_audio_transcription=types.AudioTranscriptionConfig(language_codes=["en-US"]),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction=(
            "This is an audio transcription benchmark. After listening, reply with a brief "
            "spoken acknowledgement. Do not infer or invent words in the user's speech."
        ),
    )
    transcript_parts: list[str] = []
    first_transcript_at: float | None = None
    first_output_at: float | None = None
    stream_started_at: float | None = None
    stream_ended_at: float | None = None
    turn_completed = asyncio.Event()

    async with client.aio.live.connect(model=model, config=config) as session:

        async def receive_messages() -> None:
            nonlocal first_transcript_at, first_output_at
            async for message in session.receive():
                content = message.server_content
                if content is None:
                    continue
                if content.input_transcription and content.input_transcription.text:
                    if first_transcript_at is None:
                        first_transcript_at = perf_counter()
                    transcript_parts.append(content.input_transcription.text)
                if content.model_turn and content.model_turn.parts and first_output_at is None:
                    if any(part.inline_data for part in content.model_turn.parts):
                        first_output_at = perf_counter()
                if content.turn_complete:
                    turn_completed.set()
                    return

        receiver = asyncio.create_task(receive_messages())
        try:
            for offset in range(0, len(audio_bytes), CHUNK_BYTES):
                chunk = audio_bytes[offset : offset + CHUNK_BYTES]
                now = perf_counter()
                if stream_started_at is None:
                    stream_started_at = now
                await session.send_realtime_input(
                    audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                )
                await asyncio.sleep(len(chunk) / 32000)
            stream_ended_at = perf_counter()
            await session.send_realtime_input(audio_stream_end=True)
            await asyncio.wait_for(turn_completed.wait(), timeout=45)
            await receiver
        finally:
            if not receiver.done():
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)

    transcript = " ".join(part.strip() for part in transcript_parts if part.strip())
    return {
        "transcript": transcript,
        "input_transcript_latency_ms": round((first_transcript_at - stream_started_at) * 1000, 2)
        if first_transcript_at is not None and stream_started_at is not None
        else None,
        "response_start_latency_ms": round((first_output_at - stream_ended_at) * 1000, 2)
        if first_output_at is not None and stream_ended_at is not None
        else None,
    }


async def run(max_clips: int) -> dict[str, Any]:
    if settings.gemini_api_key is None:
        raise RuntimeError("GEMINI_API_KEY is required for the live audio evaluation")
    scenarios = json.loads((EVALUATION_ROOT / "audio_scenarios.json").read_text(encoding="utf-8"))
    scenarios = scenarios[:max_clips]
    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options={"api_version": "v1alpha"},
    )
    results: list[dict[str, Any]] = []
    try:
        for scenario in scenarios:
            audio, duration = read_pcm16_mono(EVALUATION_ROOT / scenario["audio"])
            result = await transcribe_clip(client, settings.gemini_live_model, audio)
            reference = scenario["reference"]
            hypothesis = result["transcript"]
            reference_words = normalize_text(reference).split()
            hypothesis_words = normalize_text(hypothesis).split()
            reference_characters = list(normalize_text(reference).replace(" ", ""))
            hypothesis_characters = list(normalize_text(hypothesis).replace(" ", ""))
            results.append(
                {
                    "id": scenario["id"],
                    "duration_seconds": round(duration, 2),
                    "reference": reference,
                    "hypothesis": hypothesis,
                    "word_errors": edit_distance(reference_words, hypothesis_words),
                    "reference_word_count": len(reference_words),
                    "character_errors": edit_distance(reference_characters, hypothesis_characters),
                    "reference_character_count": len(reference_characters),
                    "exact_match": reference_words == hypothesis_words,
                    "input_transcript_latency_ms": result["input_transcript_latency_ms"],
                    "response_start_latency_ms": result["response_start_latency_ms"],
                }
            )
    finally:
        await client.aio.aclose()

    total_word_errors = sum(row["word_errors"] for row in results)
    total_reference_words = sum(row["reference_word_count"] for row in results)
    total_character_errors = sum(row["character_errors"] for row in results)
    total_reference_characters = sum(row["reference_character_count"] for row in results)
    transcript_latencies = [
        row["input_transcript_latency_ms"]
        for row in results
        if row["input_transcript_latency_ms"] is not None
    ]
    response_latencies = [
        row["response_start_latency_ms"]
        for row in results
        if row["response_start_latency_ms"] is not None
    ]

    def latency_summary(values: list[float]) -> dict[str, float | None]:
        if not values:
            return {"mean_ms": None, "p95_ms": None}
        ordered = sorted(values)
        return {
            "mean_ms": round(sum(ordered) / len(ordered), 2),
            "p95_ms": round(ordered[max(0, ceil(len(ordered) * 0.95) - 1)], 2),
        }

    return {
        "created_at": datetime.now(UTC).isoformat(),
        "model": settings.gemini_live_model,
        "dataset_size": len(results),
        "word_error_rate": total_word_errors / total_reference_words
        if total_reference_words
        else 0.0,
        "character_error_rate": total_character_errors / total_reference_characters
        if total_reference_characters
        else 0.0,
        "exact_match_rate": sum(row["exact_match"] for row in results) / len(results)
        if results
        else 0.0,
        "input_transcript_latency": latency_summary(transcript_latencies),
        "response_start_latency": latency_summary(response_latencies),
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-clips", type=int, choices=range(1, 6), default=5)
    parser.add_argument(
        "--acknowledge-provider-usage",
        action="store_true",
        help="Confirm that this run sends synthetic clips to Gemini and consumes API quota.",
    )
    parser.add_argument(
        "--report", type=Path, help="Optionally write the JSON report to this path."
    )
    args = parser.parse_args()
    if not args.acknowledge_provider_usage:
        parser.error("pass --acknowledge-provider-usage to run billable provider requests")

    report = asyncio.run(run(args.max_clips))
    output = json.dumps(report, indent=2)
    print(output)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
