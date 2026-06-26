"""Recommendations: I look at what genres the user has in their favorites, then find
other media in those genres they haven't reviewed or favorited. Result is cached in
Redis for a few minutes so we don't hit the DB every time."""
import logging
from models.media import Media
from models.review import Review
from models.favorite import Favorite
from models.validators import validate_positive_int
from services.user_service import ensure_user_exists
from cache.recommendations import get_cached, set_cached

log = logging.getLogger(__name__)


def get_recommendations(session, user_id: int, media_type: str | None = None) -> list:
    user_id = validate_positive_int(user_id, "user_id")
    ensure_user_exists(session, user_id)

    try:
        cached = get_cached(user_id, media_type)
    except Exception:
        cached = None
    if cached:
        log.debug("Returning cached recommendations for user %d (type=%s)", user_id, media_type)
        return cached

    # Which genres does this user like? (from their favorites.)
    user_favorite_genres = (
        session.query(Media.genre)
        .join(Favorite, Favorite.media_id == Media.id)
        .filter(Favorite.user_id == user_id)
        .distinct()
        .all()
    )
    genres = [row[0] for row in user_favorite_genres if row[0]]

    if not genres:
        log.info("No favorite genres found for user %d", user_id)
        return []

    # Don't recommend stuff they've already reviewed or favorited.
    reviewed_ids = [
        row[0]
        for row in session.query(Review.media_id).filter(Review.user_id == user_id).all()
    ]
    favorited_ids = [
        row[0]
        for row in session.query(Favorite.media_id).filter(Favorite.user_id == user_id).all()
    ]
    exclusions = list(set(reviewed_ids + favorited_ids))

    query = session.query(Media).filter(Media.genre.in_(genres))
    # Exclude already-seen media and optionally filter by type (song/movie/show).
    if exclusions:
        query = query.filter(Media.id.notin_(exclusions))
    if media_type:
        try:
            from models.enums import MediaType
            mt = MediaType(media_type)
            query = query.filter(Media.type == mt)
        except ValueError:
            pass

    recommendations = query.order_by(Media.created_at.desc()).limit(10).all()

    # Return dicts so the CLI doesn't depend on ORM objects; also easier to cache as JSON.
    result = [
        {
            "id": m.id,
            "title": m.title,
            "type": m.type.value,
            "genre": m.genre,
            "release_year": m.release_year,
            "creator": m.creator,
            "count": m.count,
        }
        for m in recommendations
    ]

    try:
        set_cached(user_id, result, media_type)
    except Exception:
        # Cache failure shouldn't break the request; we still return the result.
        log.warning("Failed to cache recommendations for user %d", user_id, exc_info=True)

    log.info("Returning %d recommendations for user %d (type=%s)", len(result), user_id, media_type)
    return result
