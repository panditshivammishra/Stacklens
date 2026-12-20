from fastapi import APIRouter, Depends

from app.auth.deps import ApiKeyIdentity, require_api_key
from app.db.redis_client import redis
from app.models import IngestBody

router = APIRouter()

STREAM_KEY = "spans:stream"


@router.post("/ingest", status_code=202)
async def ingest(
    body: IngestBody,
    identity: ApiKeyIdentity = Depends(require_api_key),
) -> dict[str, int]:
    pipe = redis.pipeline()

    for span in body.spans:
        span.service_id = identity.service_id

        pipe.xadd(
            STREAM_KEY,
            {"data": span.model_dump_json(by_alias=True)},
            maxlen=10000,
            approximate=True,
        )

    await pipe.execute()

    return {"accepted": len(body.spans)}
