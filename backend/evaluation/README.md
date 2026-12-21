# Mock evaluation

Run `uv run --no-sync python -m evaluation.run_mock_eval` from `backend`. The scenarios in `scenarios.json` exercise availability lookup, a specific-slot proposal, and an ambiguous request.

The report includes:

- Task pass rate across all deterministic assertions
- Tool accuracy by exact expected tool name
- Response completeness against scenario-specific required terms
- Transcript integrity by reading the saved user and assistant events back in order
- Mean and p95 time spent in the deterministic mock provider
- Count of proposals that remain unbooked without confirmation

This is a fast regression check with three scenarios. Its latency describes only local mock-provider execution. Transcript integrity verifies persistence and ordering. It does not measure speech recognition word error rate, voice response-start latency, or Gemini Live performance. Those require a labeled audio benchmark and a separate provider-backed run.
