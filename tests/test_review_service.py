"""Tests for review service (validation: rating, user_id, media_id, comment)."""
import pytest
from models.media import Media
from models.enums import MediaType
from models.review import Review
from services import review_service


@pytest.fixture
def media(session):
    m = Media(title="Test Song", genre="Pop", type=MediaType.SONG, creator="A", count=0)
    session.add(m)
    session.commit()
    return m


class TestAddReview:
    def test_valid(self, session, user, media):
        r = review_service.add_review(session, user.id, media.id, 5.0, "Good")
        assert r.rating == 5.0
        assert r.comment == "Good"
        assert session.query(Review).filter(Review.user_id == user.id).count() == 1

    def test_boundary_zero(self, session, user, media):
        r = review_service.add_review(session, user.id, media.id, 0.0, "")
        assert r.rating == 0.0

    def test_boundary_ten(self, session, user, media):
        r = review_service.add_review(session, user.id, media.id, 10.0, "Perfect")
        assert r.rating == 10.0

    def test_rating_too_low(self, session, user, media):
        with pytest.raises(ValueError, match="Rating must be between"):
            review_service.add_review(session, user.id, media.id, -1.0, "Bad")

    def test_rating_too_high(self, session, user, media):
        with pytest.raises(ValueError, match="Rating must be between"):
            review_service.add_review(session, user.id, media.id, 11.0, "Great")

    def test_media_not_found(self, session, user):
        with pytest.raises(ValueError, match="Media id .* not found"):
            review_service.add_review(session, user.id, 99999, 5.0, "Ok")

    def test_user_not_found(self, session, media):
        with pytest.raises(ValueError, match="User id .* not found"):
            review_service.add_review(session, 99999, media.id, 5.0, "Ok")

    def test_negative_user_id(self, session, media):
        with pytest.raises(ValueError, match="user_id must be a positive integer"):
            review_service.add_review(session, -1, media.id, 5.0, "")

    def test_negative_media_id(self, session, user):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            review_service.add_review(session, user.id, -1, 5.0, "")

    def test_comment_truncated(self, session, user, media):
        long_comment = "x" * 600
        r = review_service.add_review(session, user.id, media.id, 5.0, long_comment)
        assert len(r.comment) <= 500

    def test_none_comment(self, session, user, media):
        r = review_service.add_review(session, user.id, media.id, 5.0, None)
        assert r.comment == ""

    def test_duplicate_review_updates_existing(self, session, user, media):
        r1 = review_service.add_review(session, user.id, media.id, 5.0, "First")
        r2 = review_service.add_review(session, user.id, media.id, 8.0, "Updated")
        assert r1.id == r2.id
        assert r2.rating == 8.0
        assert r2.comment == "Updated"
        assert session.query(Review).filter(Review.user_id == user.id, Review.media_id == media.id).count() == 1


class TestGetReviewsForMedia:
    def test_returns_reviews(self, session, users, media):
        u1, u2 = users[0], users[1]
        review_service.add_review(session, u1.id, media.id, 7.0, "Nice")
        review_service.add_review(session, u2.id, media.id, 8.0, "Great")
        reviews = review_service.get_reviews_for_media(session, media.id)
        assert len(reviews) == 2

    def test_empty_for_unknown_media(self, session, media):
        reviews = review_service.get_reviews_for_media(session, media.id)
        assert reviews == []

    def test_invalid_media_id(self, session):
        with pytest.raises(ValueError, match="media_id must be a positive integer"):
            review_service.get_reviews_for_media(session, -1)
