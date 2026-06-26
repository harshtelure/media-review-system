"""When a review is added we push to Redis: (1) for each user who has this media in
favorites (except the reviewer) we append to their notifications list; (2) we append
to the media's notification list. So both "notifications for user X" and "reviews for
media Y" stay in sync without the review service knowing the logic."""
from __future__ import annotations

import json
import logging
from typing import Any

from config.db import Session
from observer.base import Observer

log = logging.getLogger(__name__)

NOTIFICATIONS_KEY_PREFIX = "notifications:"
NOTIFICATIONS_MEDIA_PREFIX = "notifications:media:"


def _notification_id(media_id: int, created_at) -> str:
    ts = created_at.timestamp() if hasattr(created_at, "timestamp") and created_at else 0
    return f"{media_id}_{ts}"


def _timestamp_iso(created_at) -> str:
    return created_at.isoformat() if hasattr(created_at, "isoformat") and created_at else ""


def _push_user_notification(user_id: int, media_id: int, comment: str, created_at, notification_id: str) -> None:
    # One JSON payload per notification so the service can parse and display easily.
    timestamp = _timestamp_iso(created_at)
    message = f"New review on media #{media_id}: {comment[:200]}" if comment else f"New review on media #{media_id}"
    payload = {
        "media_id": media_id,
        "review": comment,
        "timestamp": timestamp,
        "message": message,
        "created_at": timestamp,
        "id": notification_id,
    }
    try:
        from config.redis_client import redis_client
        key = f"{NOTIFICATIONS_KEY_PREFIX}{user_id}"
        redis_client.rpush(key, json.dumps(payload))
        log.debug("Pushed notification to %s for user %d", key, user_id)
    except Exception as e:
        log.warning("Redis push notification failed: %s", e)


def _push_media_notification(media_id: int, user_id: int, comment: str, created_at) -> None:
    # Same idea but keyed by media so we can show "recent activity on this media".
    timestamp = _timestamp_iso(created_at)
    payload = {
        "user_id": user_id,
        "review": comment,
        "timestamp": timestamp,
        "media_id": media_id,
    }
    try:
        from config.redis_client import redis_client
        key = f"{NOTIFICATIONS_MEDIA_PREFIX}{media_id}"
        redis_client.rpush(key, json.dumps(payload))
        log.debug("Pushed media notification to %s", key)
    except Exception as e:
        log.warning("Redis push media notification failed: %s", e)


class NotificationObserver(Observer):
    def update(self, event: str, data: dict[str, Any]) -> None:
        if event != "review_added":
            return
        media_id = data["media_id"]
        reviewer_id = data["user_id"]
        comment = data.get("comment") or ""
        created_at = data.get("created_at")
        nid = _notification_id(media_id, created_at)

        # Who has this media in favorites? They get a user notification (except the reviewer).
        session = Session()
        try:
            from models.favorite import Favorite
            rows = (
                session.query(Favorite.user_id)
                .filter(Favorite.media_id == media_id, Favorite.user_id != reviewer_id)
                .distinct()
                .all()
            )
            for (uid,) in rows:
                _push_user_notification(int(uid), media_id, comment, created_at, nid)
            _push_media_notification(media_id, reviewer_id, comment, created_at)
        finally:
            session.close()
