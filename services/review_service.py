"""Adding and fetching reviews. I validate first, then check user/media exist, then
either update the existing review (same user+media) or insert a new one. After commit
we notify observers so notifications and caches can update."""
import logging
from models.review import Review
from models.media import Media
from models.validators import validate_rating, validate_positive_int, validate_comment
from services.user_service import ensure_user_exists
from observer.review_observer import notify_review_added

log = logging.getLogger(__name__)


def add_review(session, user_id: int, media_id: int, rating: float, comment: str):
    user_id = validate_positive_int(user_id, "user_id")
    media_id = validate_positive_int(media_id, "media_id")
    rating = validate_rating(rating)
    comment = validate_comment(comment)

    ensure_user_exists(session, user_id)
    if session.query(Media).filter(Media.id == media_id).first() is None:
        raise ValueError(f"Media id {media_id} not found")

    # One review per user per media: update if exists, else insert.
    existing = (
        session.query(Review)
        .filter(Review.user_id == user_id, Review.media_id == media_id)
        .first()
    )
    if existing:
        existing.rating = rating
        existing.comment = comment
        review = existing
    else:
        review = Review(
            user_id=user_id,
            media_id=media_id,
            rating=rating,
            comment=comment,
        )
        session.add(review)

    session.commit()
    # Fire-and-forget to observers (notifications, top-rated cache); they use their own sessions.
    notify_review_added(user_id=user_id, media_id=media_id, comment=comment, created_at=review.created_at)
    log.info("Review added: user_id=%s media_id=%s rating=%s", user_id, media_id, rating)
    return review


def get_reviews_for_media(session, media_id: int) -> list:
    media_id = validate_positive_int(media_id, "media_id")
    reviews = (
        session.query(Review)
        .filter(Review.media_id == media_id)
        .order_by(Review.created_at.desc())
        .all()
    )
    log.info("get_reviews_for_media(%d) returned %d reviews", media_id, len(reviews))
    return reviews
