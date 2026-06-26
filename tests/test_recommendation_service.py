"""Tests for recommendation service."""
import pytest
from models.media import Media
from models.enums import MediaType
from models.favorite import Favorite
from models.review import Review
from services import recommendation_service


@pytest.fixture
def media_items(session):
    s1 = Media(title="Song A", genre="Pop", type=MediaType.SONG, creator="X", release_year=2024, count=0)
    s2 = Media(title="Song B", genre="Pop", type=MediaType.SONG, creator="Y", release_year=2024, count=0)
    m1 = Media(title="Movie A", genre="Drama", type=MediaType.MOVIE, creator="D", release_year=2023, count=90)
    session.add_all([s1, s2, m1])
    session.commit()
    return [s1, s2, m1]


class TestGetRecommendations:
    def test_returns_matching_genre(self, session, user, media_items):
        session.add(Favorite(user_id=user.id, media_id=media_items[0].id))
        session.commit()
        result = recommendation_service.get_recommendations(session, user.id)
        assert isinstance(result, list)
        for item in result:
            assert item["genre"] == "Pop"

    def test_returns_non_empty_when_matches_exist(self, session, user, media_items):
        session.add(Favorite(user_id=user.id, media_id=media_items[0].id))
        session.commit()
        result = recommendation_service.get_recommendations(session, user.id)
        assert len(result) > 0

    def test_empty_when_no_favorites(self, session, user, media_items):
        result = recommendation_service.get_recommendations(session, user.id)
        assert result == []

    def test_user_not_found(self, session):
        with pytest.raises(ValueError, match="User id .* not found"):
            recommendation_service.get_recommendations(session, 99999)

    def test_invalid_user_id(self, session):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            recommendation_service.get_recommendations(session, -1)

    def test_excludes_already_reviewed(self, session, user, media_items):
        session.add(Favorite(user_id=user.id, media_id=media_items[0].id))
        session.add(Review(user_id=user.id, media_id=media_items[1].id, rating=5.0, comment="ok"))
        session.commit()
        result = recommendation_service.get_recommendations(session, user.id)
        rec_ids = [r["id"] for r in result]
        assert media_items[1].id not in rec_ids

    def test_excludes_already_favorited(self, session, user, media_items):
        session.add(Favorite(user_id=user.id, media_id=media_items[0].id))
        session.commit()
        result = recommendation_service.get_recommendations(session, user.id)
        rec_ids = [r["id"] for r in result]
        assert media_items[0].id not in rec_ids

    def test_result_structure(self, session, user, media_items):
        session.add(Favorite(user_id=user.id, media_id=media_items[0].id))
        session.commit()
        result = recommendation_service.get_recommendations(session, user.id)
        for item in result:
            assert "id" in item
            assert "title" in item
            assert "type" in item
            assert "genre" in item

    def test_filter_by_media_type(self, session, user, media_items):
        session.add(Favorite(user_id=user.id, media_id=media_items[0].id))
        session.add(Favorite(user_id=user.id, media_id=media_items[2].id))
        session.commit()
        result_all = recommendation_service.get_recommendations(session, user.id)
        result_songs = recommendation_service.get_recommendations(session, user.id, media_type="song")
        result_movies = recommendation_service.get_recommendations(session, user.id, media_type="movie")
        assert len(result_songs) <= len(result_all)
        assert len(result_movies) <= len(result_all)
        for item in result_songs:
            assert item["type"] == "song"
        for item in result_movies:
            assert item["type"] == "movie"
