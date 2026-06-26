"""Tests for favorite service."""
import pytest
from models.media import Media
from models.enums import MediaType
from models.favorite import Favorite
from services import favorite_service


@pytest.fixture
def media(session):
    m = Media(title="Fav Song", genre="Pop", type=MediaType.SONG, creator="A", count=0)
    session.add(m)
    session.commit()
    return m


@pytest.fixture
def two_media(session):
    s = Media(title="Song X", genre="Pop", type=MediaType.SONG, creator="A", count=0)
    m = Media(title="Movie X", genre="Drama", type=MediaType.MOVIE, creator="D", count=90)
    session.add_all([s, m])
    session.commit()
    return [s, m]


class TestAddFavorite:
    def test_valid(self, session, user, media):
        fav = favorite_service.add_favorite(session, user.id, media.id)
        assert fav.user_id == user.id
        assert fav.media_id == media.id

    def test_duplicate_raises(self, session, user, media):
        favorite_service.add_favorite(session, user.id, media.id)
        with pytest.raises(ValueError, match="already a favorite"):
            favorite_service.add_favorite(session, user.id, media.id)

    def test_media_not_found(self, session, user):
        with pytest.raises(ValueError, match="Media id .* not found"):
            favorite_service.add_favorite(session, user.id, 99999)

    def test_user_not_found(self, session, media):
        with pytest.raises(ValueError, match="User id .* not found"):
            favorite_service.add_favorite(session, 99999, media.id)

    def test_negative_user_id(self, session, media):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            favorite_service.add_favorite(session, -1, media.id)

    def test_negative_media_id(self, session, user):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            favorite_service.add_favorite(session, user.id, -1)


class TestGetFavorites:
    def test_returns_favorites(self, session, user, two_media):
        for m in two_media:
            favorite_service.add_favorite(session, user.id, m.id)
        favs = favorite_service.get_favorites(session, user.id)
        assert len(favs) == 2

    def test_empty(self, session, user, media):
        favs = favorite_service.get_favorites(session, user.id)
        assert favs == []

    def test_invalid_user_id(self, session):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            favorite_service.get_favorites(session, 0)


class TestRemoveFavorite:
    def test_valid(self, session, user, media):
        favorite_service.add_favorite(session, user.id, media.id)
        favorite_service.remove_favorite(session, user.id, media.id)
        assert favorite_service.get_favorites(session, user.id) == []

    def test_not_found(self, session, user, media):
        with pytest.raises(ValueError, match="Favorite not found"):
            favorite_service.remove_favorite(session, user.id, media.id)
