import os
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

ROOT_ENV = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(ROOT_ENV)


def _clean_dsn(dsn: str) -> str:
    """Drop channel_binding (Neon adds it): asyncpg would send it as a server setting."""
    parts = urlsplit(dsn)
    if "channel_binding" not in parts.query:
        return dsn
    kept = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(kept)))


DATABASE_URL = _clean_dsn(os.getenv("DATABASE_URL", ""))
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
# Unset: incident vectors are stored in Postgres with pgvector instead.
QDRANT_URL = os.getenv("QDRANT_URL") or None
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

AGENT_MODELS = os.getenv("AGENT_MODELS", "gemini:gemini-2.5-flash")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or None

PORT = int(os.getenv("PY_PORT", "4001"))

# Spans older than this are deleted; 0 keeps them forever.
SPAN_RETENTION_DAYS = int(os.getenv("SPAN_RETENTION_DAYS", "0"))

JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-insecure-secret-change-me")
JWT_ALGORITHM = "HS256"
JWT_TTL_HOURS = int(os.getenv("JWT_TTL_HOURS", "168"))

DASHBOARD_ORIGIN = os.getenv("DASHBOARD_ORIGIN", "http://localhost:3000")

COOKIE_NAME = "stacklens_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

API_KEY_PREFIX_LEN = 12
