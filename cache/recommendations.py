"""Recommendation results are cached in Redis with a short TTL so we don't recompute
on every request. Key is per user and optionally per media type (song/movie/show)."""
import json
from config.redis_client import redis_client
from models.enums import MediaType

CACHE_TTL_SECONDS = 300  # 5 minutes; balance between freshness and DB load


def _key(user_id: int, media_type: str | None = None) -> str:
    if not media_type:
        return f"recommend:{user_id}"
    return f"recommend:{user_id}:{media_type}"


def get_cached(user_id: int, media_type: str | None = None):
    raw = redis_client.get(_key(user_id, media_type))
    if raw is None:
        return None
    return json.loads(raw)


def set_cached(user_id: int, recommendations: list, media_type: str | None = None):
    redis_client.setex(
        _key(user_id, media_type),
        CACHE_TTL_SECONDS,
        json.dumps(recommendations),
    )


def invalidate_for_user(user_id: int):
    # When the user adds a review we invalidate so their next recommend call is fresh.
    keys = [
        _key(user_id),
        _key(user_id, MediaType.SONG.value),
        _key(user_id, MediaType.MOVIE.value),
        _key(user_id, MediaType.SHOW.value),
    ]
    for k in keys:
        redis_client.delete(k)
