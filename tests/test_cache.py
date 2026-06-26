"""Tests for the caching layer (top_rated_cache and recommendations)."""
import json
import pytest
from models.media import Media
from models.enums import MediaType
from models.review import Review
from datetime import datetime, timezone


class TestTopRatedCache:
    def test_recompute_updates_redis(self, session, users, mock_redis):
        from cache.top_rated_cache import recompute_top_rated

        u1, u2 = users[0], users[1]
        media = Media(title="CachedSong", genre="Pop", type=MediaType.SONG, creator="A", count=0)
        session.add(media)
        session.commit()

        session.add(Review(user_id=u1.id, media_id=media.id, rating=8.0, comment="good"))
        session.add(Review(user_id=u2.id, media_id=media.id, rating=6.0, comment="ok"))
        session.commit()

        recompute_top_rated(session, media.id)

        scores = mock_redis._sorted_sets.get("top_rated", {})
        key = f"CachedSong::{media.id}"
        assert key in scores
        assert scores[key] > 0

    def test_recompute_nonexistent_media_is_safe(self, session, mock_redis):
        from cache.top_rated_cache import recompute_top_rated

        recompute_top_rated(session, 99999)

    def test_get_top_rated_empty(self, mock_redis):
        from cache.top_rated_cache import get_top_rated

        result = get_top_rated(10)
        assert result == []

    def test_get_top_rated_returns_ranked_order(self, session, users, mock_redis):
        """Two media items should appear in correct order by Bayesian score."""
        from cache.top_rated_cache import recompute_top_rated, get_top_rated

        u1, u2 = users[0], users[1]
        low = Media(title="LowRated", genre="Pop", type=MediaType.SONG, creator="A", count=0)
        high = Media(title="HighRated", genre="Pop", type=MediaType.SONG, creator="B", count=0)
        session.add_all([low, high])
        session.commit()
        session.add(Review(user_id=u1.id, media_id=low.id, rating=2.0, comment=""))
        session.add(Review(user_id=u2.id, media_id=low.id, rating=2.0, comment=""))
        session.add(Review(user_id=u1.id, media_id=high.id, rating=9.0, comment=""))
        session.add(Review(user_id=u2.id, media_id=high.id, rating=9.0, comment=""))
        session.commit()

        recompute_top_rated(session, low.id)
        recompute_top_rated(session, high.id)

        result = get_top_rated(10, session=session)
        assert len(result) == 2
        # Each row: (id, title, release_year, creator, count, genre, type, score)
        assert result[0][1] == "HighRated"
        assert result[1][1] == "LowRated"
        assert result[0][7] > result[1][7]

    def test_build_full_cache(self, session, user, mock_redis):
        from cache.top_rated_cache import build_full_cache

        m1 = Media(title="S1", genre="Pop", type=MediaType.SONG, creator="A", count=0)
        m2 = Media(title="M1", genre="Drama", type=MediaType.MOVIE, creator="D", count=90)
        session.add_all([m1, m2])
        session.commit()

        session.add(Review(user_id=user.id, media_id=m1.id, rating=9.0, comment=""))
        session.commit()

        build_full_cache(session)

    def test_bayesian_score_normalizes(self, session, users, mock_redis):
        """Songs and movies with same reviews should get similar scores."""
        from cache.top_rated_cache import recompute_top_rated

        u1, u2 = users[0], users[1]
        song = Media(title="TestSong", genre="Pop", type=MediaType.SONG, creator="A", count=50000)
        movie = Media(title="TestMovie", genre="Drama", type=MediaType.MOVIE, creator="D", count=90)
        session.add_all([song, movie])
        session.commit()

        for mid in [song.id, movie.id]:
            session.add(Review(user_id=u1.id, media_id=mid, rating=8.0, comment=""))
            session.add(Review(user_id=u2.id, media_id=mid, rating=9.0, comment=""))
        session.commit()

        recompute_top_rated(session, song.id)
        recompute_top_rated(session, movie.id)

        scores = mock_redis._sorted_sets.get("top_rated", {})
        song_score = scores.get(f"TestSong::{song.id}", 0)
        movie_score = scores.get(f"TestMovie::{movie.id}", 0)

        assert abs(song_score - movie_score) < 2.0, (
            f"Song ({song_score:.2f}) and movie ({movie_score:.2f}) scores "
            f"should be comparable with Bayesian normalization"
        )


class TestRecommendationCache:
    def test_set_and_get(self, mock_redis):
        from cache.recommendations import set_cached, get_cached

        data = [{"id": 1, "title": "X"}]
        set_cached(42, data)
        result = get_cached(42)
        assert result == data

    def test_get_returns_none_when_missing(self, mock_redis):
        from cache.recommendations import get_cached

        assert get_cached(999) is None

    def test_invalidate(self, mock_redis):
        from cache.recommendations import set_cached, get_cached, invalidate_for_user

        set_cached(42, [{"id": 1}])
        invalidate_for_user(42)
        assert get_cached(42) is None

    def test_ttl_is_positive(self):
        from cache.recommendations import CACHE_TTL_SECONDS

        assert CACHE_TTL_SECONDS > 0, "CACHE_TTL_SECONDS must be positive for Redis SETEX"
