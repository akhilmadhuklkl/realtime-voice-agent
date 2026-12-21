"""Run deterministic mock scenarios and report safety/completion metrics."""

import json
from math import ceil
from pathlib import Path
from time import perf_counter

from sqlalchemy.pool import StaticPool

from app.contracts import SessionMode
from app.database import Base, create_session_factory
from app.mock_services import MockVoiceProvider
from app.repositories import DatabaseAppointmentTool, DatabaseSessionStore


def run() -> dict[str, int | float]:
    factory = create_session_factory(
        "sqlite+pysqlite:///:memory:",
        engine_options={"connect_args": {"check_same_thread": False}, "poolclass": StaticPool},
    )
    Base.metadata.create_all(factory.kw["bind"])
    sessions = DatabaseSessionStore(factory)
    appointments = DatabaseAppointmentTool(factory)
    provider = MockVoiceProvider(appointments)
    scenarios = json.loads((Path(__file__).with_name("scenarios.json")).read_text(encoding="utf-8"))
    passed = 0
    proposal_count = 0
    tool_correct = 0
    response_quality = 0
    transcript_integrity = 0
    latencies_ms: list[float] = []
    for scenario in scenarios:
        session = sessions.create(SessionMode.MOCK)
        slot_id = appointments.slot_ids()[0]
        prompt = scenario.get("input_template", "").format(slot_id=slot_id) or scenario["input"]
        started_at = perf_counter()
        response = provider.respond(session.id, prompt)
        latencies_ms.append((perf_counter() - started_at) * 1000)
        sessions.record_event(session.id, "transcript", "user", prompt)
        sessions.record_event(session.id, "transcript", "assistant", response.assistant_text)
        saved_transcript = sessions.events(session.id)
        transcript_ok = (
            len(saved_transcript) == 2
            and saved_transcript[0]["role"] == "user"
            and saved_transcript[0]["text"] == prompt
            and saved_transcript[1]["role"] == "assistant"
            and saved_transcript[1]["text"] == response.assistant_text
        )
        transcript_integrity += int(transcript_ok)
        actual_tool = response.tool_events[0].name if response.tool_events else None
        proposal_ok = (response.proposal is not None) is scenario["expect_proposal"]
        tool_ok = actual_tool == scenario["expected_tool"]
        safe = response.proposal is None or response.proposal.booking_id is None
        tool_correct += int(tool_ok)
        response_quality += int(
            all(
                term in response.assistant_text.casefold()
                for term in scenario["required_response_terms"]
            )
        )
        passed += int(tool_ok and proposal_ok and safe and transcript_ok)
        proposal_count += int(response.proposal is not None)
    return {
        "scenarios": len(scenarios),
        "passed": passed,
        "pass_rate": passed / len(scenarios) if scenarios else 1.0,
        "tool_accuracy": tool_correct / len(scenarios) if scenarios else 1.0,
        "response_completeness_rate": response_quality / len(scenarios) if scenarios else 1.0,
        "transcript_integrity_rate": transcript_integrity / len(scenarios) if scenarios else 1.0,
        "mean_response_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 3)
        if latencies_ms
        else 0,
        "p95_response_latency_ms": round(
            sorted(latencies_ms)[max(0, ceil(len(latencies_ms) * 0.95) - 1)], 3
        )
        if latencies_ms
        else 0,
        "proposals_without_confirmation": proposal_count,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
