import asyncio

import httpx

from app.main import app


async def _get_health() -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get("/health")


async def _preflight(origin: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.options(
            "/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )


def test_health_reports_ok() -> None:
    response = asyncio.run(_get_health())

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_loopback_development_ports_only() -> None:
    allowed = asyncio.run(_preflight("http://127.0.0.1:59012"))
    rejected = asyncio.run(_preflight("https://example.com"))

    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:59012"
    assert "access-control-allow-origin" not in rejected.headers

