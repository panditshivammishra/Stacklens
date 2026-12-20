import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth.crypto import generate_api_key, new_id
from app.auth.deps import CurrentUser, require_user
from app.db.postgres import execute, query

router = APIRouter(prefix="/api", tags=["admin"])

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,48}[a-z0-9]$")


class CreateServiceBody(BaseModel):
    name: str = Field(min_length=2, max_length=50)


def service_row_id(org_id: str, name: str) -> str:
    return f"{org_id}:{name}"


async def issue_key(org_id: str, service_id: str) -> str:
    raw_key, prefix, key_hash = generate_api_key()
    await execute(
        """INSERT INTO api_keys (id, org_id, service_id, key_prefix, key_hash)
           VALUES ($1, $2, $3, $4, $5)""",
        new_id(),
        org_id,
        service_id,
        prefix,
        key_hash,
    )
    return raw_key


@router.post("/services", status_code=status.HTTP_201_CREATED)
async def create_service(
    body: CreateServiceBody,
    user: CurrentUser = Depends(require_user),
) -> dict[str, str]:
    if not NAME_RE.match(body.name):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Name must be lowercase letters, digits, dot, dash or underscore "
            "(e.g. payment-service)",
        )

    service_id = service_row_id(user.org_id, body.name)

    existing = await query("SELECT id FROM services WHERE id = $1", service_id)
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Service '{body.name}' already exists in this org"
        )

    await execute(
        """INSERT INTO services (id, name, org_id, first_seen, last_seen)
           VALUES ($1, $2, $3, NOW(), NOW())""",
        service_id,
        body.name,
        user.org_id,
    )

    raw_key = await issue_key(user.org_id, service_id)

    return {
        "service_id": service_id,
        "name": body.name,
        "api_key": raw_key,
        "warning": "Copy this key now — it will never be shown again.",
    }


@router.get("/services/manage")
async def list_my_services(
    user: CurrentUser = Depends(require_user),
) -> list[dict]:
    return await query(
        """SELECT s.id,
                  s.name,
                  s.first_seen,
                  s.last_seen,
                  COUNT(k.id) FILTER (WHERE k.revoked_at IS NULL) AS active_keys
             FROM services s
             LEFT JOIN api_keys k ON k.service_id = s.id
            WHERE s.org_id = $1
            GROUP BY s.id, s.name, s.first_seen, s.last_seen
            ORDER BY s.name""",
        user.org_id,
    )


@router.get("/keys")
async def list_keys(user: CurrentUser = Depends(require_user)) -> list[dict]:
    return await query(
        """SELECT id, service_id, key_prefix, created_at, last_used_at, revoked_at
             FROM api_keys
            WHERE org_id = $1
            ORDER BY created_at DESC""",
        user.org_id,
    )


@router.post("/keys", status_code=status.HTTP_201_CREATED)
async def create_key(
    body: CreateServiceBody,
    user: CurrentUser = Depends(require_user),
) -> dict[str, str]:
    service_id = service_row_id(user.org_id, body.name)

    owned = await query(
        "SELECT id FROM services WHERE id = $1 AND org_id = $2", service_id, user.org_id
    )
    if not owned:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such service in your org")

    raw_key = await issue_key(user.org_id, service_id)
    return {"service_id": service_id, "api_key": raw_key,
            "warning": "Copy this key now — it will never be shown again."}


@router.delete("/keys/{key_id}")
async def revoke_key(
    key_id: str,
    user: CurrentUser = Depends(require_user),
) -> dict[str, bool]:
    rows = await query(
        """UPDATE api_keys
              SET revoked_at = NOW()
            WHERE id = $1
              AND org_id = $2            -- cannot revoke another org's key
              AND revoked_at IS NULL
        RETURNING id""",
        key_id,
        user.org_id,
    )
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Key not found or already revoked")
    return {"revoked": True}
