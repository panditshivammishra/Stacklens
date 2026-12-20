from typing import Any

from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse

from app import config
from app.agent.embeddings import EMBEDDING_DIM

COLLECTION = "incidents"

_client: AsyncQdrantClient | None = None


def get_client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY)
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
