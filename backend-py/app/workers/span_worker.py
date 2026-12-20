import asyncio
import json
import time
from typing import Any

from redis.exceptions import ResponseError

from app import config
from app.db.postgres import execute
from app.db.redis_client import redis
from app.routes.sse import broadcast_spans
from app.workers.activity import is_idle, mark_active

STREAM_KEY = "spans:stream"
GROUP = "span-workers"
CONSUMER = "worker-1"
BATCH_SIZE = 100
BLOCK_MS = 2000


async def ensure_consumer_group(start_id: str = "$") -> None:
    try:
        await redis.xgroup_create(STREAM_KEY, GROUP, id=start_id, mkstream=True)
    except ResponseError as err:
        if "BUSYGROUP" not in str(err):
            raise


async def persist_spans(spans: list[dict[str, Any]]) -> None:
    if not spans:
        return

    for service_id in {s["serviceId"] for s in spans}:
        await execute(
            """INSERT INTO services (id, name, first_seen, last_seen)
               VALUES ($1, $1, NOW(), NOW())
               ON CONFLICT (id) DO UPDATE SET last_seen = NOW()""",
            service_id,
        )

    for s in spans:
        await execute(
            """INSERT INTO spans
                 (trace_id, span_id, parent_span_id, service_id, operation,
                  start_time, duration, status, metadata)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
               ON CONFLICT (span_id) DO NOTHING""",
            s["traceId"],
            s["spanId"],
            s.get("parentSpanId"),
            s["serviceId"],
            s["operation"],
            int(s["startTime"]),
            int(s["duration"]) if s.get("duration") is not None else None,
            s["status"],
            json.dumps(s.get("metadata") or {}),
        )


EDGE_WINDOW = "24 hours"
EDGE_REBUILD_INTERVAL_S = 60


async def rebuild_service_edges() -> None:
    await execute(
        f"""INSERT INTO service_edges
              (from_service_id, to_service_id, call_count, avg_duration_ms, updated_at)
            SELECT parent.service_id,
                   child.service_id,
                   COUNT(*),
                   COALESCE(ROUND(AVG(child.duration))::int, 0),
                   NOW()
              FROM spans child
              JOIN spans parent ON parent.span_id = child.parent_span_id
             WHERE child.created_at > NOW() - INTERVAL '{EDGE_WINDOW}'
               AND parent.service_id <> child.service_id   -- same service = internal call
             GROUP BY parent.service_id, child.service_id
            ON CONFLICT (from_service_id, to_service_id) DO UPDATE
              SET call_count      = EXCLUDED.call_count,      -- replace, don't add
                  avg_duration_ms = EXCLUDED.avg_duration_ms,
                  updated_at      = NOW()"""
    )

    await execute(
        f"DELETE FROM service_edges WHERE updated_at < NOW() - INTERVAL '{EDGE_WINDOW}'"
    )


RETENTION_INTERVAL_S = 3600


async def delete_old_spans() -> None:
    if config.SPAN_RETENTION_DAYS <= 0:
        return
    await execute(
        "DELETE FROM spans WHERE created_at < NOW() - make_interval(days => $1)",
        config.SPAN_RETENTION_DAYS,
    )


async def service_edge_builder() -> None:
    next_cleanup = 0.0
    while True:
        try:
            await asyncio.sleep(EDGE_REBUILD_INTERVAL_S)
            if is_idle():
                continue
            await rebuild_service_edges()
            if time.monotonic() >= next_cleanup:
                await delete_old_spans()
                next_cleanup = time.monotonic() + RETENTION_INTERVAL_S
        except asyncio.CancelledError:
            raise
        except Exception as err:         # noqa: BLE001
            print(f"Service edge builder error: {err}")


def parse_messages(
    messages: list[tuple[str, dict[str, str]]],
) -> tuple[list[dict[str, Any]], list[str]]:
    spans: list[dict[str, Any]] = []
    ids: list[str] = []
    for msg_id, fields in messages:
        ids.append(msg_id)
        raw = fields.get("data")
        if raw:
            try:
                spans.append(json.loads(raw))
            except json.JSONDecodeError:
                pass
    return spans, ids


async def recover_pending() -> None:
    result = await redis.xreadgroup(
        GROUP, CONSUMER, streams={STREAM_KEY: "0"}, count=BATCH_SIZE
    )
    if not result or not result[0][1]:
        return
    spans, ids = parse_messages(result[0][1])
    print(f"Span worker: recovering {len(ids)} pending messages")
    await persist_spans(spans)
    if ids:
        await redis.xack(STREAM_KEY, GROUP, *ids)


async def span_worker() -> None:
    await ensure_consumer_group()
    await recover_pending()
    print("Span worker started — consuming spans:stream")

    while True:
        try:
            result = await redis.xreadgroup(
                GROUP, CONSUMER,
                streams={STREAM_KEY: ">"},
                count=BATCH_SIZE,
                block=BLOCK_MS,
            )
            if not result:
                continue

            mark_active()
            spans, ids = parse_messages(result[0][1])
            await persist_spans(spans)
            broadcast_spans(spans)

            if ids:
                await redis.xack(STREAM_KEY, GROUP, *ids)
                print(f"Span worker: persisted {len(spans)} spans")

        except asyncio.CancelledError:
            raise
        except Exception as err:             # noqa: BLE001
            print(f"Span worker error: {err}")
            await asyncio.sleep(1)
            if "NOGROUP" in str(err):
                # Redis restarted without persistence and forgot the group. Read from
                # the start so spans queued since the restart are not skipped.
                try:
                    await ensure_consumer_group(start_id="0")
                except Exception as group_err:  # noqa: BLE001
                    print(f"Span worker could not recreate group: {group_err}")
