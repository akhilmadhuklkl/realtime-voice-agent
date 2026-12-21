"""FastAPI application entry point."""

from fastapi import FastAPI

app = FastAPI(
    title="Realtime Voice Agent API",
    version="0.1.0",
    description="Local-first API foundation for the realtime voice agent project.",
)


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok"}
