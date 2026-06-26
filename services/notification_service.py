"""Notifications live in Redis: per-user list (when someone reviews a favorite) and
per-media list (reviews for that media). We flush when the user views them so they
don't pile up forever. I kept a DB-based get_media_notifications in case we need it later."""
import json
import logging
from datetime import datetime
from types import SimpleNamespace

from models.review import Review
from models.validators import validate_positive_int

log = logging.getLogger(__name__)

NOTIFICATIONS_KEY_PREFIX = "notifications:"
NOTIFICATIONS_MEDIA_PREFIX = "notifications:media:"


def _item(media_id: int, message: str, created_at, notification_id: str) -> SimpleNamespace:
    return SimpleNamespace(
        media_id=media_id,
        message=message,
        created_at=created_at,
        id=notification_id,
    )


def _parse_created_at(s: str):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def get_user_notifications(session, user_id: int, count: int = 20):
    # Read from Redis list; return newest first, capped at count.
    user_id = validate_positive_int(user_id, "user_id")
    try:
        from config.redis_client import redis_client
        key = f"{NOTIFICATIONS_KEY_PREFIX}{user_id}"
        raw_list = redis_client.lrange(key, 0, -1)
    except Exception as e:
        log.warning("Redis notifications unavailable: %s", e)
        return []

    result = []
    for raw in (raw_list or []):
        try:
            payload = json.loads(raw) if isinstance(raw, str) else json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, TypeError):
            continue
        created_at = _parse_created_at(payload.get("created_at") or payload.get("timestamp"))
        result.append(_item(
            media_id=int(payload.get("media_id", 0)),
            message=payload.get("message", ""),
            created_at=created_at,
            notification_id=payload.get("id", ""),
        ))
    result.reverse()
    result = result[:count]
    log.info("Fetched %d notifications for user %d from Redis", len(result), user_id)
    return result


def flush_user_notifications(user_id: int) -> None:
    # Called after the user views their list so we don't show the same notifications again.
    user_id = validate_positive_int(user_id, "user_id")
    try:
        from config.redis_client import redis_client
        key = f"{NOTIFICATIONS_KEY_PREFIX}{user_id}"
        redis_client.delete(key)
        log.debug("Flushed notifications for user %d", user_id)
    except Exception as e:
        log.warning("Redis flush notifications failed: %s", e)


def get_media_notifications_from_redis(media_id: int, count: int = 20) -> list:
    # Same idea as user notifications but keyed by media_id; used when viewing one media's activity.
    media_id = validate_positive_int(media_id, "media_id")
    try:
        from config.redis_client import redis_client
        key = f"{NOTIFICATIONS_MEDIA_PREFIX}{media_id}"
        raw_list = redis_client.lrange(key, 0, -1)
    except Exception as e:
        log.warning("Redis media notifications unavailable: %s", e)
        return []

    result = []
    for raw in (raw_list or []):
        try:
            payload = json.loads(raw) if isinstance(raw, str) else json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, TypeError):
            continue
        ts = payload.get("timestamp") or ""
        result.append(SimpleNamespace(
            user_id=int(payload.get("user_id", 0)),
            review=payload.get("review", ""),
            timestamp=ts,
            created_at=_parse_created_at(ts),
        ))
    result.reverse()
    result = result[:count]
    log.info("Fetched %d media notifications for media %d from Redis", len(result), media_id)
    return result


def flush_media_notifications(media_id: int) -> None:
    # Clear after viewing so we don't show duplicates.
    media_id = validate_positive_int(media_id, "media_id")
    try:
        from config.redis_client import redis_client
        key = f"{NOTIFICATIONS_MEDIA_PREFIX}{media_id}"
        redis_client.delete(key)
        log.debug("Flushed notifications for media %d", media_id)
    except Exception as e:
        log.warning("Redis flush media notifications failed: %s", e)


def _notification_id(media_id: int, created_at) -> str:
    ts = created_at.timestamp() if created_at and hasattr(created_at, "timestamp") else 0
    return f"{media_id}_{ts}"


def get_media_notifications(session, media_id: int, count: int = 20):
    # Fallback: get recent reviews from DB if we're not using Redis for this.
    media_id = validate_positive_int(media_id, "media_id")
    rows = (
        session.query(Review.media_id, Review.comment, Review.created_at)
        .filter(Review.media_id == media_id)
        .order_by(Review.created_at.desc())
        .limit(count)
        .all()
    )
    result = [
        _item(
            media_id=r.media_id,
            message=f"New review: {(r.comment or '')[:200]}" or "New review",
            created_at=r.created_at,
            notification_id=_notification_id(r.media_id, r.created_at),
        )
        for r in rows
    ]
    log.info("Fetched %d notifications for media %d from DB", len(result), media_id)
    return result
