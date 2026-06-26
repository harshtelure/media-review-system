"""Single Redis client used by top-rated cache, recommendations cache, and notifications.
I read host/port from env so we can point at Docker or another machine without code changes."""
import os
import redis

REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
REDIS_DB = int(os.environ.get("REDIS_DB", "0"))

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    decode_responses=True,  # Get strings back instead of bytes so we don't have to decode everywhere
)