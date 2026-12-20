from typing import Any

from qdrant_client import AsyncQdrantClient, models

from app import config
from app.agent.embeddings import EMBEDDING_DIM

COLLECTION = "incidents"

_client: AsyncQdrantClient | None = None


def get_client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=config.QDRANT_URL)
    return _client


async def ensure_collection() -> None:
    if EMBEDDING_DIM == 0:
        print("[RAG] No embedding provider configured — skipping Qdrant setup")
        return

    client = get_client()
    if not await client.collection_exists(COLLECTION):
        await client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(size=EMBEDDING_DIM, distance=models.Distance.COSINE),
        )
        print(f"[RAG] Created Qdrant collection '{COLLECTION}' (dim={EMBEDDING_DIM})")


async def upsert_incident(incident_id: str, vector: list[float], payload: dict[str, Any]) -> None:
    await get_client().upsert(
        COLLECTION,
        points=[models.PointStruct(id=incident_id, vector=vector, payload=payload)],
    )


async def search_similar(vector: list[float], limit: int = 3) -> list[dict[str, Any]]:
    points = await get_client().search(COLLECTION, query_vector=vector, limit=limit)
    return [{"score": point.score, **(point.payload or {})} for point in points]
