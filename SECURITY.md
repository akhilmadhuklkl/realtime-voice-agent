# Security policy

This repository is not yet deployed and is not intended for production use. Do not commit API keys, database credentials, private transcripts, or sensitive audio.

The realtime provider key belongs on the backend. Browser sessions must use provider-supported short-lived credentials or server-mediated session setup. Validate and authorize tool requests on the backend, and require explicit confirmation for booking changes.

For a suspected issue, avoid including secrets or private user data in a public report. Security contact instructions will be added before a production release.
