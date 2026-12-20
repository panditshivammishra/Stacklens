import asyncio
import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.auth.deps import CurrentUser, require_user
from app.db.postgres import query
from app.routes.query import service_ids_for_org

router = APIRouter()

HEARTBEAT_S = 20  # below the 30s idle timeout common to proxies


@dataclass(eq=False)
class Client:
    queue: asyncio.Queue[str] = field(default_factory=asyncio.Queue)
    org_id: str = ""
    user_id: str = ""
    service_ids: set[str] = field(default_factory=set)


clients: set[Client] = set()


def _to_row_shape(span: dict[str, Any]) -> dict[str, Any]:
    return {
        "trace_id": span.get("traceId"),
        "span_id": span.get("spanId"),
        "parent_span_id": span.get("parentSpanId"),
        "service_id": span.get("serviceId"),
        "operation": span.get("operation"),
        "start_time": span.get("startTime"),
        "duration": span.get("duration"),
        "status": span.get("status"),
        "metadata": span.get("metadata") or {},
    }


def broadcast_spans(spans: list[dict[str, Any]]) -> None:
    if not clients:
        return

    rows = [_to_row_shape(s) for s in spans]

    for client in clients:
        mine = [s for s in rows if s.get("service_id") in client.service_ids]
        if not mine:
            continue
        payload = f"event: spans\ndata: {json.dumps(mine)}\n\n"
        client.queue.put_nowait(payload)


def broadcast(event: str, data: Any, org_id: str) -> None:
    payload = f"event: {event}\ndata: {json.dumps(data)}\n\n"
    for client in clients:
        if client.org_id == org_id:
            client.queue.put_nowait(payload)


@router.get("/api/sse")
async def sse(user: CurrentUser = Depends(require_user)) -> StreamingResponse:
    client = Client(
        org_id=user.org_id,
        user_id=user.id,
        service_ids=set(await service_ids_for_org(user.org_id)),
    )
    clients.add(client)

    async def stream() -> AsyncGenerator[str, None]:
        try:
            yield ": connected\n\n"
            while True:
                try:
                    payload = await asyncio.wait_for(client.queue.get(), HEARTBEAT_S)
                    yield payload
                except asyncio.TimeoutError:
                    still_valid = await query(
                        "SELECT id FROM users WHERE id = $1 AND org_id = $2",
                        client.user_id,
                        client.org_id,
                    )
                    if not still_valid:
                        break

                    client.service_ids = set(await service_ids_for_org(client.org_id))
                    yield ": heartbeat\n\n"
        finally:
            clients.discard(client)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            # no-transform: a proxy that gzips the stream would buffer it
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
