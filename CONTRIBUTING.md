# Contributing

This is a local-first learning and portfolio project. Keep changes small, tested, and documented. Do not commit credentials, personal conversation data, or generated model/audio files.

Before implementation work is considered ready, run the relevant Python lint/tests and frontend typecheck/tests/build. CI will become the authoritative shared check as the foundation is implemented.

Use mock voice sessions and mock appointments for deterministic tests. Provider calls must be behind an adapter, and consequential booking changes must be confirmed by the user.
