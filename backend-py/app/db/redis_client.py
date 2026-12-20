import redis.asyncio as aioredis

from app import config

redis = aioredis.from_url(config.REDIS_URL, decode_responses=True)
