"""Favorites are just user+media pairs. I check user and media exist first, then
reject if already favorited (no duplicate rows). Remove just deletes the row."""
import logging
from models.favorite import Favorite
from models.media import Media
from models.validators import validate_positive_int
from services.user_service import ensure_user_exists

log = logging.getLogger(__name__)


def add_favorite(session, user_id: int, media_id: int):
    user_id = validate_positive_int(user_id, "user_id")
    media_id = validate_positive_int(media_id, "media_id")

    ensure_user_exists(session, user_id)
    if session.query(Media).filter(Media.id == media_id).first() is None:
        raise ValueError(f"Media id {media_id} not found")

    # Composite PK would reject duplicate anyway; we give a clear error instead.
    existing = (
        session.query(Favorite)
        .filter(Favorite.user_id == user_id, Favorite.media_id == media_id)
        .first()
    )
    if existing:
        raise ValueError(f"Media {media_id} is already a favorite for user {user_id}")

    fav = Favorite(user_id=user_id, media_id=media_id)
    session.add(fav)
    session.commit()
    log.info("Favorite added: user_id=%d media_id=%d", user_id, media_id)
    return fav


def get_favorites(session, user_id: int) -> list:
    user_id = validate_positive_int(user_id, "user_id")
    favs = (
        session.query(Favorite)
        .filter(Favorite.user_id == user_id)
        .all()
    )
    log.info("get_favorites(user_id=%d) returned %d items", user_id, len(favs))
    return favs


def remove_favorite(session, user_id: int, media_id: int):
    user_id = validate_positive_int(user_id, "user_id")
    media_id = validate_positive_int(media_id, "media_id")

    fav = (
        session.query(Favorite)
        .filter(Favorite.user_id == user_id, Favorite.media_id == media_id)
        .first()
    )
    if fav is None:
        raise ValueError(f"Favorite not found for user {user_id}, media {media_id}")

    session.delete(fav)
    session.commit()
    log.info("Favorite removed: user_id=%d media_id=%d", user_id, media_id)
