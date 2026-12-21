# Mock evaluation

Run `uv run --no-sync python -m evaluation.run_mock_eval` from `backend`. The scenarios in `scenarios.json` exercise availability lookup, a specific-slot proposal, and an ambiguous request.

The report includes:

- Task pass rate across all deterministic assertions
- Tool accuracy by exact expected tool name
- Response completeness against scenario-specific required terms
- Transcript integrity by reading the saved user and assistant events back in order
- Mean and p95 time spent in the deterministic mock provider
- Count of proposals that remain unbooked without confirmation

This is a fast regression check with three scenarios. Its latency describes only local mock-provider execution. Transcript integrity verifies persistence and ordering. It makes no claim about speech recognition quality or Gemini Live latency. Those are covered separately by the opt-in labeled audio run below.

## Labeled audio benchmark

Five fixed, synthetic English utterances are stored in `audio/` with references in `audio_scenarios.json`. The clips are mono PCM16 at 16 kHz, matching the Gemini Live input format. They cover availability, a specific time, a spoken correction, confirmation safety, and rescheduling. The PowerShell generator uses Windows System.Speech. Its voice can vary by machine, so the committed WAV files are the canonical test set. Reference text follows standard written-number formatting for time and duration expressions, and WER/CER ignore case and punctuation.

Run the opt-in provider evaluation from `backend` with `uv run --no-sync python -m evaluation.run_live_audio_eval --acknowledge-provider-usage`. It uses `GEMINI_API_KEY` and `GEMINI_LIVE_MODEL` from `.env`, streams the synthetic clips to Gemini Live, and reports aggregate word error rate (WER), character error rate (CER), exact-match rate, first input-transcript latency, and response-start latency. Use `--max-clips 1` to make a one-clip smoke run or `--report evaluation/reports/live.json` to save a result. This command is excluded from CI because it calls the quota-limited provider and may incur charges.

WER and CER use case- and punctuation-normalized text. This small, single-speaker TTS set is a repeatable regression baseline, not a representative measure of accents, natural speech, noise, or production users.
