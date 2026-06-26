"""User notifications: Redis list per user (payload: media_id, review, timestamp). Media notifications: Redis list (notifications:media:{id}), flush on view."""
import pytest
from models.media import Media
from models.enums import MediaType
from services import notification_service, review_service, favorite_service


@pytest.fixture
def media(session):
    m = Media(title="Notify Song", genre="Pop", type=MediaType.SONG, creator="A", count=0)
    session.add(m)
    session.commit()
    return m


class TestGetUserNotifications:
    """User notifications = list in Redis (notifications:{user_id}), filled by observer on new review."""

    def test_empty_when_no_notifications_in_redis(self, session, users, media):
        result = notification_service.get_user_notifications(session, users[0].id)
        assert result == []

    def test_empty_when_favorited_but_no_other_reviews(self, session, users, media):
        u_a = users[0]
        favorite_service.add_favorite(session, u_a.id, media.id)
        result = notification_service.get_user_notifications(session, u_a.id)
        assert result == []

    def test_shows_review_on_favorited_media_by_other_user(self, session, users, media, mock_redis):
        u_a, u_b = users[0], users[1]
        favorite_service.add_favorite(session, u_a.id, media.id)
        review_service.add_review(session, u_b.id, media.id, 8.0, "Great!")
        notes = notification_service.get_user_notifications(session, u_a.id)
        assert len(notes) == 1
        assert "Great!" in notes[0].message
        assert notes[0].media_id == media.id
        assert notes[0].id is not None
        assert isinstance(notes[0].id, str)
        assert str(media.id) in notes[0].id

    def test_excludes_own_reviews(self, session, users, media):
        u_a = users[0]
        favorite_service.add_favorite(session, u_a.id, media.id)
        review_service.add_review(session, u_a.id, media.id, 8.0, "Self review")
        notes = notification_service.get_user_notifications(session, u_a.id)
        assert len(notes) == 0

    def test_invalid_user_id_raises(self, session):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            notification_service.get_user_notifications(session, -1)

    def test_flush_clears_list(self, session, users, media, mock_redis):
        u_a, u_b = users[0], users[1]
        favorite_service.add_favorite(session, u_a.id, media.id)
        review_service.add_review(session, u_b.id, media.id, 8.0, "Great!")
        notes = notification_service.get_user_notifications(session, u_a.id)
        assert len(notes) == 1
        notification_service.flush_user_notifications(u_a.id)
        notes_after = notification_service.get_user_notifications(session, u_a.id)
        assert len(notes_after) == 0


class TestFlushUserNotifications:
    def test_flush_invalid_user_id_raises(self):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            notification_service.flush_user_notifications(-1)


class TestGetMediaNotifications:
    """Media notifications = recent reviews for that media (from DB)."""

    def test_empty_initially(self, session, media):
        result = notification_service.get_media_notifications(session, media.id)
        assert result == []

    def test_shows_review_after_added(self, session, users, media):
        review_service.add_review(session, users[0].id, media.id, 8.0, "Nice song")
        notes = notification_service.get_media_notifications(session, media.id)
        assert len(notes) == 1
        assert "Nice song" in notes[0].message

    def test_invalid_media_id_raises(self, session):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            notification_service.get_media_notifications(session, -1)


class TestGetMediaNotificationsFromRedis:
    """Media notifications from Redis list notifications:media:{media_id}; flushed after view."""

    def test_empty_when_no_entries(self, session, media, mock_redis):
        result = notification_service.get_media_notifications_from_redis(media.id)
        assert result == []

    def test_shows_entry_after_review_pushed_by_observer(self, session, users, media, mock_redis):
        review_service.add_review(session, users[0].id, media.id, 8.0, "Nice song")
        notes = notification_service.get_media_notifications_from_redis(media.id)
        assert len(notes) == 1
        assert notes[0].user_id == users[0].id
        assert notes[0].review == "Nice song"
        assert notes[0].timestamp is not None

    def test_flush_clears_media_list(self, session, users, media, mock_redis):
        review_service.add_review(session, users[0].id, media.id, 7.0, "Cool")
        notes = notification_service.get_media_notifications_from_redis(media.id)
        assert len(notes) == 1
        notification_service.flush_media_notifications(media.id)
        notes_after = notification_service.get_media_notifications_from_redis(media.id)
        assert len(notes_after) == 0

    def test_invalid_media_id_raises(self):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            notification_service.get_media_notifications_from_redis(-1)


class TestFlushMediaNotifications:
    def test_flush_invalid_media_id_raises(self):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            notification_service.flush_media_notifications(-1)
