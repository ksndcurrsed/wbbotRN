import os
from redis import asyncio as aioredis

_REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
_REDIS_PORT = int(os.environ.get("REDIS_PORT", 6379))

redis_pool = aioredis.from_url(f"redis://{_REDIS_HOST}:{_REDIS_PORT}", decode_responses=True)

async def get_redis():
    return redis_pool
