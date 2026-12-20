from dataclasses import dataclass

from fastapi import Cookie, Header, HTTPException, status

from app import config
from app.auth.crypto import read_session_token, verify_api_key
from app.db.postgres import execute, query


@dataclass
class CurrentUser:
    id: str
    org_id: str
    email: str
    role: str


@dataclass
class ApiKeyIdentity:
    key_id: str
    org_id: str
    service_id: str


async def require_user(
    stacklens_session: str | None = Cookie(default=None),
) -> CurrentUser:
    if not stacklens_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")

    payload = read_session_token(stacklens_session)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalid or expired")

    rows = await query(
        "SELECT id, org_id, email, role FROM users WHERE id = $1",
        payload.get("sub"),
    )
    if not rows:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")

    r = rows[0]
    return CurrentUser(id=r["id"], org_id=r["org_id"], email=r["email"], role=r["role"])


async def require_api_key(
    x_api_key: str | None = Header(default=None, alias="x-api-key"),
) -> ApiKeyIdentity:
    if not x_api_key:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing x-api-key header — create a key in the dashboard and set "
            "apiKey in your SDK config",
        )

    prefix = x_api_key[: config.API_KEY_PREFIX_LEN]
    rows = await query(
        """SELECT id, org_id, service_id, key_hash
             FROM api_keys
            WHERE key_prefix = $1
              AND revoked_at IS NULL""",
        prefix,
    )

    for row in rows:
        if verify_api_key(x_api_key, row["key_hash"]):
            try:
                await execute(
                    "UPDATE api_keys SET last_used_at = NOW() WHERE id = $1", row["id"]
                )
            except Exception:  # noqa: BLE001
                pass
            return ApiKeyIdentity(
                key_id=row["id"], org_id=row["org_id"], service_id=row["service_id"]
            )

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
