import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.agent.detector import anomaly_detector
from app.agent.vectorstore import ensure_collection
from app.db.postgres import close_db, init_db
from app.db.redis_client import redis
from app.routes import admin, auth, ingest, query, sse
from app.workers.span_worker import service_edge_builder, span_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await redis.ping()
    try:
        await ensure_collection()
    except Exception as err:  # noqa: BLE001
        # The vector store only powers incident search; tracing must start without it.
        print(f"[RAG] Vector store unavailable, continuing without it: {err}")
    worker = asyncio.create_task(span_worker())
    detector = asyncio.create_task(anomaly_detector())
    edges = asyncio.create_task(service_edge_builder())
    print("Stacklens backend (Python) ready")

    yield

    worker.cancel()
    detector.cancel()
    edges.cancel()
    await redis.aclose()
    await close_db()


app = FastAPI(title="Stacklens", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.DASHBOARD_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "x-api-key"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(ingest.router)
app.include_router(query.router)
app.include_router(sse.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
