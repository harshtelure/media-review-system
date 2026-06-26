"""Tests for the Observer design pattern (Subject, Observer ABC, concrete observers)."""
import pytest
from observer.base import Observer, Subject


class _CountingObserver(Observer):
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    def update(self, event, data):
        self.events.append((event, data))


class _FailingObserver(Observer):
    def update(self, event, data):
        raise RuntimeError("boom")


class TestSubject:
    def test_attach_and_notify(self):
        subject = Subject()
        obs = _CountingObserver()
        subject.attach(obs)
        subject.notify("test_event", {"key": "value"})
        assert len(obs.events) == 1
        assert obs.events[0] == ("test_event", {"key": "value"})

    def test_detach(self):
        subject = Subject()
        obs = _CountingObserver()
        subject.attach(obs)
        subject.detach(obs)
        subject.notify("test_event", {})
        assert len(obs.events) == 0

    def test_detach_nonexistent_is_safe(self):
        subject = Subject()
        obs = _CountingObserver()
        subject.detach(obs)

    def test_duplicate_attach_ignored(self):
        subject = Subject()
        obs = _CountingObserver()
        subject.attach(obs)
        subject.attach(obs)
        subject.notify("evt", {})
        assert len(obs.events) == 1

    def test_multiple_observers(self):
        subject = Subject()
        obs_a = _CountingObserver()
        obs_b = _CountingObserver()
        subject.attach(obs_a)
        subject.attach(obs_b)
        subject.notify("evt", {"x": 1})
        assert len(obs_a.events) == 1
        assert len(obs_b.events) == 1

    def test_failing_observer_does_not_break_others(self):
        subject = Subject()
        failing = _FailingObserver()
        healthy = _CountingObserver()
        subject.attach(failing)
        subject.attach(healthy)
        subject.notify("evt", {})
        assert len(healthy.events) == 1


class TestNotificationObserver:
    def test_review_added_runs_without_error(self, session, user):
        from models.media import Media
        from models.enums import MediaType
        from observer.review_observer import notification_observer

        media = Media(title="ObsTestSong", genre="Pop", type=MediaType.SONG, creator="A", count=0)
        session.add(media)
        session.commit()

        notification_observer.update("review_added", {
            "user_id": user.id,
            "media_id": media.id,
            "comment": "Great song!",
        })
        # No subscription model; observer is a no-op.

    def test_review_added_pushes_to_media_redis_list(self, session, user, mock_redis):
        from datetime import datetime, timezone
        from models.media import Media
        from models.enums import MediaType
        from observer.notification_observer import NotificationObserver
        from services import notification_service

        media = Media(title="ObsMediaList", genre="Rock", type=MediaType.SONG, creator="B", count=0)
        session.add(media)
        session.commit()
        created_at = datetime.now(timezone.utc)

        obs = NotificationObserver()
        obs.update("review_added", {
            "user_id": user.id,
            "media_id": media.id,
            "comment": "Great!",
            "created_at": created_at,
        })
        notes = notification_service.get_media_notifications_from_redis(media.id)
        assert len(notes) == 1
        assert notes[0].user_id == user.id
        assert notes[0].review == "Great!"
        assert notes[0].timestamp is not None

    def test_ignores_non_review_events(self):
        from observer.notification_observer import NotificationObserver

        obs = NotificationObserver()
        obs.update("some_other_event", {})


class TestCacheObserver:
    def test_handles_review_added(self, session, user, mock_redis):
        from models.media import Media
        from models.enums import MediaType
        from observer.cache_observer import CacheObserver

        media = Media(title="CacheTestSong", genre="Pop", type=MediaType.SONG, creator="A", count=0)
        session.add(media)
        session.commit()

        obs = CacheObserver()
        obs.update("review_added", {
            "user_id": user.id,
            "media_id": media.id,
            "comment": "Nice",
        })

    def test_ignores_non_review_events(self):
        from observer.cache_observer import CacheObserver

        obs = CacheObserver()
        obs.update("some_other_event", {})
