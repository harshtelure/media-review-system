"""Single place that owns the "review added" subject and wires up observers. The service
just calls notify_review_added() after commit; observers run in the same process but
use their own DB sessions so we don't hold the main transaction open."""
from __future__ import annotations

from observer.base import Subject
from observer.notification_observer import NotificationObserver
from observer.cache_observer import CacheObserver

review_subject = Subject()
notification_observer = NotificationObserver()
review_subject.attach(notification_observer)
review_subject.attach(CacheObserver())


def notify_review_added(*, user_id: int, media_id: int, comment: str = "", created_at=None) -> None:
    review_subject.notify("review_added", {
        "user_id": user_id,
        "media_id": media_id,
        "comment": comment,
        "created_at": created_at,
    })
