from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.core.config import Settings
from backend.app.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    for name in ("APP_NAME", "ENVIRONMENT", "GEMINI_API_KEY", "GEMINI_MODEL_ID"):
        monkeypatch.delenv(f"TESTPILOT_{name}", raising=False)
    app = create_app(Settings(_env_file=None))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def test_root_returns_metadata(client: AsyncClient) -> None:
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json() == {"name": "TestPilot", "version": "0.1.0", "environment": "local"}


async def test_health_works_without_gemini_credentials(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_swagger_ui_and_openapi_are_available(client: AsyncClient) -> None:
    docs = await client.get("/docs")
    schema = await client.get("/openapi.json")

    assert docs.status_code == 200
    assert "Swagger UI" in docs.text
    assert schema.status_code == 200
    assert {"/", "/api/v1/health"} <= schema.json()["paths"].keys()


async def test_factory_reads_environment_and_keeps_credentials_private(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TESTPILOT_APP_NAME", "TestPilot QA")
    monkeypatch.setenv("TESTPILOT_ENVIRONMENT", "test")
    monkeypatch.setenv("TESTPILOT_GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("TESTPILOT_GEMINI_MODEL_ID", "fake-test-model")

    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        metadata = (await client.get("/")).json()
        schema = (await client.get("/openapi.json")).text

    assert metadata == {"name": "TestPilot QA", "version": "0.1.0", "environment": "test"}
    assert "fake-test-key" not in schema
    assert "fake-test-model" not in schema
