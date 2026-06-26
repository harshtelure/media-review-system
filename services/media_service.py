"""All media CRUD and search go through here so the CLI doesn't touch the DB directly.
I delegate creation to the factory so we keep type-specific logic in one place."""
import logging
from models.media import Media
from models.enums import MediaType
from models.validators import validate_non_empty_string, validate_positive_int
from factory.media_factory import MediaFactory

log = logging.getLogger(__name__)


def get_all(session, media_type: str = None) -> list:
    q = session.query(Media)
    if media_type:
        mt = _parse_media_type(media_type)
        q = q.filter(Media.type == mt)
    results = q.order_by(Media.created_at.desc()).all()
    log.info("get_all returned %d results (type=%s)", len(results), media_type)
    return results


def _escape_like(value: str) -> str:
    # So search for "50%" doesn't match everything; SQL LIKE treats % and _ specially.
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search(session, title_term: str = None, media_type: str = None) -> list:
    if title_term is not None:
        title_term = title_term.strip()
    # Require at least one filter so we don't accidentally return the whole DB.
    if not title_term and not media_type:
        raise ValueError("Provide at least a title search term or a media type filter")

    q = session.query(Media)
    if title_term:
        escaped = _escape_like(title_term)
        q = q.filter(Media.title.ilike(f"%{escaped}%", escape="\\"))
    if media_type:
        mt = _parse_media_type(media_type)
        q = q.filter(Media.type == mt)

    results = q.all()
    log.info(
        "search(title=%r, type=%s) returned %d results",
        title_term, media_type, len(results),
    )
    return results


def get_by_id(session, media_id: int):
    media = session.query(Media).filter(Media.id == media_id).first()
    if media:
        log.debug("get_by_id(%d) -> %s", media_id, media.title)
    else:
        log.debug("get_by_id(%d) -> not found", media_id)
    return media


def create_media(session, media_type: str, **kwargs):
    # Factory does validation and builds the right Media; we just add and commit.
    media = MediaFactory.create(media_type, **kwargs)
    session.add(media)
    session.commit()
    log.info("Created %s id=%d title=%r", media_type, media.id, media.title)
    return media


def _parse_media_type(raw: str) -> MediaType:
    try:
        return MediaType(raw.lower())
    except ValueError:
        raise ValueError(
            f"Invalid media_type '{raw}'. Valid: {', '.join(MediaType.values())}"
        )
