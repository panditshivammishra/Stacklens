import asyncio
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.deps import CurrentUser, require_user
from app.db.postgres import query

router = APIRouter()


async def service_ids_for_org(org_id: str) -> list[str]:
    rows = await query("SELECT id FROM services WHERE org_id = $1", org_id)
    return [r["id"] for r in rows]


async def _scoped_ids(user: CurrentUser, requested: str | None) -> list[str]:
    owned = await service_ids_for_org(user.org_id)
    if requested is None:
        return owned
    return [requested] if requested in owned else []


@router.get("/api/services")
async def services(user: CurrentUser = Depends(require_user)) -> list[dict[str, Any]]:
    return await query(
        """SELECT
             s.id,
             s.name,
             s.last_seen,
             COUNT(sp.id)                                            AS total_spans,
             SUM(CASE WHEN sp.status = 'error' THEN 1 ELSE 0 END)   AS error_count,
             ROUND(
               PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY sp.duration)
             )::int                                                  AS p95_ms
           FROM services s
           LEFT JOIN spans sp ON sp.service_id = s.id
             AND sp.created_at > NOW() - INTERVAL '1 hour'
           WHERE s.org_id = $1
           GROUP BY s.id, s.name, s.last_seen
           ORDER BY s.last_seen DESC""",
        user.org_id,
    )


@router.get("/api/spans")
async def spans(
    serviceId: str | None = None,
    limit: int = 100,
    since: datetime | None = None,
    user: CurrentUser = Depends(require_user),
) -> list[dict[str, Any]]:
    allowed = await _scoped_ids(user, serviceId)
    if not allowed:
        return []

    params: list[Any] = [limit, allowed]
    where = " AND s.service_id = ANY($2)"
    if since:
        params.append(since)
        where += f" AND s.created_at > ${len(params)}"

    return await query(
        f"""SELECT * FROM spans s
            WHERE 1=1 {where}
            ORDER BY created_at DESC
            LIMIT $1""",
        *params,
    )


@router.get("/api/trace/{trace_id}")
async def trace(
    trace_id: str,
    user: CurrentUser = Depends(require_user),
) -> list[dict[str, Any]]:
    allowed = await service_ids_for_org(user.org_id)
    if not allowed:
        return []

    rows = await query(
        """SELECT * FROM spans
           WHERE trace_id = $1
             AND service_id = ANY($2)
           ORDER BY start_time ASC""",
        trace_id,
        allowed,
    )

    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trace not found")
    return rows


@router.get("/api/service-map")
async def service_map(user: CurrentUser = Depends(require_user)) -> dict[str, Any]:
    allowed = await service_ids_for_org(user.org_id)
    if not allowed:
        return {"nodes": [], "edges": []}

    nodes, edges = await asyncio.gather(
        query(
            "SELECT id, name, last_seen FROM services WHERE org_id = $1 ORDER BY name",
            user.org_id,
        ),
        query(
            """SELECT from_service_id, to_service_id, call_count, avg_duration_ms
               FROM service_edges
              WHERE from_service_id = ANY($1)
                AND to_service_id   = ANY($1)
              ORDER BY call_count DESC""",
            allowed,
        ),
    )
    return {"nodes": nodes, "edges": edges}


@router.get("/api/incidents")
async def incidents(user: CurrentUser = Depends(require_user)) -> list[dict[str, Any]]:
    allowed = await service_ids_for_org(user.org_id)
    if not allowed:
        return []
    return await query(
        """SELECT * FROM incidents
            WHERE service_id = ANY($1)
            ORDER BY detected_at DESC
            LIMIT 50""",
        allowed,
    )


@router.get("/api/stats")
async def stats(
    serviceId: str | None = None,
    user: CurrentUser = Depends(require_user),
) -> dict[str, Any]:
    allowed = await _scoped_ids(user, serviceId)
    if not allowed:
        return {"total": 0, "errors": 0, "p95_ms": None, "rps": 0}

    rows = await query(
        """SELECT
              COUNT(*)                                            AS total,
              SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END)  AS errors,
              ROUND(
                PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration)
              )::int                                              AS p95_ms,
              ROUND(
                COUNT(*) FILTER (WHERE created_at > NOW() - INTERVAL '60 seconds')
                / 60.0, 2
              )                                                   AS rps
            FROM spans
            WHERE created_at > NOW() - INTERVAL '1 hour'
              AND service_id = ANY($1)""",
        allowed,
    )
    return rows[0]
