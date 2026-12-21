# Contributing

This is a local-first learning and portfolio project. Keep changes small, tested, and documented. Do not commit credentials, personal conversation data, or generated user audio. The committed evaluation WAV files are synthetic fixtures.

Before implementation work is considered ready, run the relevant backend lint/tests, frontend lint/typecheck, production build, and browser workflow test. GitHub Actions runs the shared checks on pushes and pull requests targeting `main`. The live provider benchmark is opt-in and must not be added to routine CI because it consumes provider quota.

Use mock voice sessions and mock appointments for deterministic tests. Provider calls must be behind an adapter, and consequential booking changes must be confirmed by the user.
