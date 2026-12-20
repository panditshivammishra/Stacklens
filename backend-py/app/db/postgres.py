from pathlib import Path
from typing import Any

import asyncpg

from app import config

_pool: asyncpg.Pool | None = None


async def init_db() -> None:
    global _pool
    _pool = await asyncpg.create_pool(
        dsn=config.DATABASE_URL,
        min_size=1,
        max_size=20,
        command_timeout=5,
    )
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    async with _pool.acquire() as conn:
        await conn.execute(schema)


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB not initialized — init_db() must run at startup")
    return _pool


async def query(sql: str, *params: Any) -> list[dict[str, Any]]:
    rows = await get_pool().fetch(sql, *params)
    return [dict(r) for r in rows]


async def execute(sql: str, *params: Any) -> str:
    return await get_pool().execute(sql, *params)


async def close_db() -> None:
    if _pool is not None:
        await _pool.close()
