"""Incident vectors: Qdrant when QDRANT_URL is set, otherwise pgvector in Postgres."""

import json
from typing import Any

from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse

from app import config
from app.agent.embeddings import EMBEDDING_DIM
from app.db.postgres import execute, query

COLLECTION = "incidents"
PG_TABLE = "incident_embeddings"

_client: AsyncQdrantClient | None = None


def get_client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY)
    return _client


async def ensure_collection() -> None:
    if EMBEDDING_DIM == 0:
        print("[RAG] No embedding provider configured — skipping vector store setup")
        return

    if not config.QDRANT_URL:
        await execute("CREATE EXTENSION IF NOT EXISTS vector")
        # No index: pgvector's HNSW/IVFFlat stop at 2000 dimensions, and an exact
        # scan is fast for the number of incidents one deployment collects.
        await execute(
            f"""CREATE TABLE IF NOT EXISTS {PG_TABLE} (
                  id         TEXT PRIMARY KEY,
                  embedding  vector({EMBEDDING_DIM}) NOT NULL,
                  payload    JSONB NOT NULL
                )"""
        )
        return

    client = get_client()
    if not await client.collection_exists(COLLECTION):
        await client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(size=EMBEDDING_DIM, distance=models.Distance.COSINE),
        )
        print(f"[RAG] Created Qdrant collection '{COLLECTION}' (dim={EMBEDDING_DIM})")


async def upsert_incident(incident_id: str, vector: list[float], payload: dict[str, Any]) -> None:
    if not config.QDRANT_URL:
        await execute(
            f"""INSERT INTO {PG_TABLE} (id, embedding, payload)
                VALUES ($1, $2::text::vector, $3)
                ON CONFLICT (id) DO UPDATE
                  SET embedding = EXCLUDED.embedding, payload = EXCLUDED.payload""",
            incident_id, json.dumps(vector), json.dumps(payload),
        )
        return

    await get_client().upsert(
        COLLECTION,
        points=[models.PointStruct(id=incident_id, vector=vector, payload=payload)],
    )


async def search_similar(vector: list[float], limit: int = 3) -> list[dict[str, Any]]:
    if not config.QDRANT_URL:
        # <=> is cosine distance; 1 - distance is the similarity Qdrant reports.
        rows = await query(
            f"""SELECT 1 - (embedding <=> $1::text::vector) AS score, payload
                  FROM {PG_TABLE}
                 ORDER BY embedding <=> $1::text::vector
                 LIMIT $2""",
            json.dumps(vector), limit,
        )
        return [{"score": r["score"], **json.loads(r["payload"])} for r in rows]

    client = get_client()
    try:
        points = (await client.query_points(COLLECTION, query=vector, limit=limit)).points
    except UnexpectedResponse as err:
        if err.status_code != 404:
            raise
        # Servers before 1.10 (docker-compose pins 1.9.2) only have the search endpoint,
        # which 1.19 removed.
        points = await client.search(COLLECTION, query_vector=vector, limit=limit)
    return [{"score": point.score, **(point.payload or {})} for point in points]
