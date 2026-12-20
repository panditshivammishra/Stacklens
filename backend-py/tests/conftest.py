import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit

import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app import config
from app.main import app

# The suite writes and deletes rows, and .env may point at a hosted database.
if urlsplit(config.DATABASE_URL).hostname not in ("localhost", "127.0.0.1"):
    pytest.exit("Refusing to run tests: DATABASE_URL is not a local database", returncode=2)


@pytest_asyncio.fixture
async def client():
    async with LifespanManager(app, startup_timeout=60, shutdown_timeout=60):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as c:
            yield c


@dataclass
class Org:
    client: AsyncClient
    email: str
    org_id: str
    service_name: str
    service_id: str
    api_key: str


async def _signup(c: AsyncClient) -> tuple[str, str]:
    email = f"test-{uuid.uuid4().hex[:12]}@example.com"
    res = await c.post("/auth/signup", json={
        "email": email,
        "password": "test-password-123",
        "org_name": f"Test Org {uuid.uuid4().hex[:6]}",
    })
    assert res.status_code == 201, res.text
    return email, res.json()["org_id"]


async def _create_service(c: AsyncClient, name: str) -> tuple[str, str]:
    res = await c.post("/api/services", json={"name": name})
    assert res.status_code == 201, res.text
    body = res.json()
    return body["service_id"], body["api_key"]


@pytest_asyncio.fixture
async def org(client) -> Org:
    email, org_id = await _signup(client)
    name = f"svc-{uuid.uuid4().hex[:8]}"
    service_id, api_key = await _create_service(client, name)
    return Org(client, email, org_id, name, service_id, api_key)


@pytest_asyncio.fixture
async def other_org(client) -> Org:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c2:
        email, org_id = await _signup(c2)
        name = f"svc-{uuid.uuid4().hex[:8]}"
        service_id, api_key = await _create_service(c2, name)
        yield Org(c2, email, org_id, name, service_id, api_key)


def span(service_id: str = "ignored-by-server", **overrides) -> dict:
    base = {
        "traceId": f"trace-{uuid.uuid4().hex[:12]}",
        "spanId": f"span-{uuid.uuid4().hex[:12]}",
        "serviceId": service_id,
        "operation": "GET /test",
        "startTime": 1_700_000_000_000,
        "duration": 42,
        "status": "ok",
    }
    base.update(overrides)
    return base
