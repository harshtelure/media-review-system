"""After a review is added we need to refresh the top-rated sorted set for that media
and invalidate the recommender cache for that user so next time they get fresh results.
I do this in an observer so the review flow doesn't have to know about Redis."""
from __future__ import annotations

import logging
from typing import Any

from config.db import Session
from observer.base import Observer

log = logging.getLogger(__name__)


class CacheObserver(Observer):
    def update(self, event: str, data: dict[str, Any]) -> None:
        if event != "review_added":
            return
        media_id = data["media_id"]
        user_id = data["user_id"]
        try:
            from cache.top_rated_cache import recompute_top_rated
            from cache.recommendations import invalidate_for_user

            session = Session()
            try:
                recompute_top_rated(session, media_id)
            finally:
                session.close()
            invalidate_for_user(user_id)
        except Exception:
            # If Redis is down we don't want to break the app; just log and continue.
            log.warning("Post-review cache update failed (Redis down?)", exc_info=True)
