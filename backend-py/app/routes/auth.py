from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field

from app import config
from app.auth.crypto import (
    create_session_token,
    hash_password,
    new_id,
    verify_password,
)
from app.auth.deps import CurrentUser, require_user
from app.db.postgres import execute, query

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    org_name: str = Field(min_length=1, max_length=80)


class LoginBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=config.COOKIE_NAME,
        value=token,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite="lax",
        max_age=config.JWT_TTL_HOURS * 3600,
        path="/",
    )


@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(body: SignupBody, response: Response) -> dict[str, str]:
    existing = await query("SELECT id FROM users WHERE email = $1", body.email)
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Could not create account")

    org_id = new_id()
    user_id = new_id()

    await execute("INSERT INTO orgs (id, name) VALUES ($1, $2)", org_id, body.org_name)
    await execute(
        """INSERT INTO users (id, org_id, email, password_hash, role)
           VALUES ($1, $2, $3, $4, 'owner')""",
        user_id,
        org_id,
        body.email,
        hash_password(body.password),
    )

    _set_session_cookie(response, create_session_token(user_id, org_id))
    return {"id": user_id, "email": body.email, "org_id": org_id, "role": "owner"}


@router.post("/login")
async def login(body: LoginBody, response: Response) -> dict[str, str]:
    rows = await query(
        "SELECT id, org_id, email, password_hash, role FROM users WHERE email = $1",
        body.email,
    )

    if not rows or not verify_password(body.password, rows[0]["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    user = rows[0]
    _set_session_cookie(response, create_session_token(user["id"], user["org_id"]))
    return {
        "id": user["id"],
        "email": user["email"],
        "org_id": user["org_id"],
        "role": user["role"],
    }


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(config.COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: CurrentUser = Depends(require_user)) -> dict[str, str]:
    return {
        "id": user.id,
        "email": user.email,
        "org_id": user.org_id,
        "role": user.role,
    }
