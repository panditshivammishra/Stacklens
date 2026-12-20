"""Behaviour that free managed hosting depends on."""

import asyncio
import time
import uuid

import pytest

from app import config
from app.agent import vectorstore
from app.config import _clean_dsn
from app.db.postgres import execute, query
from app.db.redis_client import redis
from app.workers import activity
from app.workers.span_worker import STREAM_KEY, delete_old_spans, persist_spans

from .conftest import span


def test_channel_binding_is_removed_from_the_dsn():
    dsn = "postgresql://u:p%40ss@host/db?sslmode=require&channel_binding=require"
    assert _clean_dsn(dsn) == "postgresql://u:p%40ss@host/db?sslmode=require"


def test_other_dsns_are_untouched():
    dsn = "postgresql://u:p@host/db?sslmode=require"
    assert _clean_dsn(dsn) == dsn


def test_idle_only_after_a_quiet_period(monkeypatch):
    activity.mark_active()
    assert not activity.is_idle()
    monkeypatch.setattr(
        activity, "_last_span_at", time.monotonic() - activity.IDLE_AFTER_S - 1)
    assert activity.is_idle()
    activity.mark_active()
    assert not activity.is_idle()


async def test_worker_survives_redis_losing_its_data(client, org):
    await redis.delete(STREAM_KEY)  # what a restart without persistence looks like
    s = span()
    res = await client.post(
        "/ingest", json={"spans": [s]}, headers={"x-api-key": org.api_key})
    assert res.status_code == 202

    async with asyncio.timeout(15):
        while not await query("SELECT 1 FROM spans WHERE span_id = $1", s["spanId"]):
            await asyncio.sleep(0.1)


async def test_retention_deletes_only_old_spans(client, org, monkeypatch):
    monkeypatch.setattr(config, "SPAN_RETENTION_DAYS", 7)
    old, new = span(org.service_id), span(org.service_id)
    await persist_spans([old, new])
    await execute(
        "UPDATE spans SET created_at = NOW() - INTERVAL '8 days' WHERE span_id = $1",
        old["spanId"])

    await delete_old_spans()

    rows = await query("SELECT span_id FROM spans WHERE service_id = $1", org.service_id)
    assert [r["span_id"] for r in rows] == [new["spanId"]]


@pytest.fixture(params=["qdrant", "pgvector"])
async def vector_store(request, client, monkeypatch):
    name = f"test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(vectorstore, "EMBEDDING_DIM", 3072)

    if request.param == "qdrant":
        monkeypatch.setattr(vectorstore, "_client", None)
        monkeypatch.setattr(vectorstore, "COLLECTION", name)
        await vectorstore.ensure_collection()
        yield
        await vectorstore.get_client().delete_collection(name)
        return

    if not await query("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'"):
        pytest.skip("this Postgres has no pgvector")
    monkeypatch.setattr(config, "QDRANT_URL", None)
    monkeypatch.setattr(vectorstore, "PG_TABLE", name)
    await vectorstore.ensure_collection()
    yield
    await execute(f"DROP TABLE {name}")


async def test_vector_search_returns_the_nearest_first(vector_store):
    def vec(*head: float) -> list[float]:
        return [*head, *([0.0] * (3072 - len(head)))]

    for v, name in ((vec(1.0, 0.0), "x"), (vec(0.0, 1.0), "y")):
        await vectorstore.upsert_incident(str(uuid.uuid4()), v, {"name": name})

    # Qdrant applies upserts asynchronously
    async with asyncio.timeout(10):
        while len(found := await vectorstore.search_similar(vec(0.9, 0.1))) < 2:
            await asyncio.sleep(0.1)
    assert [f["name"] for f in found] == ["x", "y"]
    assert found[0]["score"] == pytest.approx(0.9939, abs=1e-3)
