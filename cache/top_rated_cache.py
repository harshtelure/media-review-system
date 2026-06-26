"""Top-rated list is stored in Redis as sorted sets (score = Bayesian average) so we can
read it fast without querying the DB. We only count reviews from the last 5 years so
old hits don't dominate. When Redis is empty we fall back to computing from DB."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import func
from models.media import Media
from models.review import Review
from config.redis_client import redis_client
from models.enums import MediaType

CACHE_KEY_ALL = "top_rated"
PRIOR_MEAN = 5.0   # Bayesian prior so new items with few reviews don't swing too much
MIN_REVIEWS = 3


def _cache_key(media_type: str | None) -> str:
    if not media_type:
        return CACHE_KEY_ALL
    return f"{CACHE_KEY_ALL}:{media_type}"


def _five_years_ago():
    return datetime.now(timezone.utc) - timedelta(days=5 * 365)


def _bayesian_score(avg_rating: float, review_count: int, prior: float = PRIOR_MEAN, m: int = MIN_REVIEWS) -> float:
    # Pulls the average toward the prior when there are few reviews; avoids 1 five-star ruling the list.
    return (avg_rating * review_count + prior * m) / (review_count + m)


def recompute_top_rated(session, media_id: int):
    media = session.query(Media).filter(Media.id == media_id).first()
    if not media:
        return

    cutoff = _five_years_ago()
    avg_rating = (
        session.query(func.avg(Review.rating))
        .filter(Review.media_id == media_id)
        .filter(Review.created_at >= cutoff)
        .scalar()
    ) or 0.0
    review_count = (
        session.query(func.count(Review.id))
        .filter(Review.media_id == media_id)
        .filter(Review.created_at >= cutoff)
        .scalar()
    ) or 0
    score = _bayesian_score(float(avg_rating), int(review_count))
    # Store as "Title::id" so we can parse back to fetch full media row when reading from Redis.
    member = f"{media.title}::{media_id}"

    for key in (CACHE_KEY_ALL, _cache_key(media.type.value if media.type else None)):
        if key:
            redis_client.zadd(key, {member: score})


def get_top_rated_from_db(session, count: int = 10, media_type: str | None = None) -> list:
    cutoff = _five_years_ago()
    subq = (
        session.query(
            Review.media_id,
            func.avg(Review.rating).label("avg_rating"),
            func.count(Review.id).label("review_count"),
        )
        .filter(Review.created_at >= cutoff)
        .group_by(Review.media_id)
    ).subquery()
    q = (
        session.query(Media.id, Media.title, Media.release_year, Media.creator, Media.count, Media.genre, Media.type, subq.c.avg_rating, subq.c.review_count)
        .join(subq, Media.id == subq.c.media_id)
    )
    if media_type:
        try:
            mt = MediaType(media_type)
            q = q.filter(Media.type == mt)
        except ValueError:
            pass
    rows = q.all()
    scored = [
        (mid, title, release_year, creator, count_val, genre, mtype, _bayesian_score(float(ar), int(rc)))
        for mid, title, release_year, creator, count_val, genre, mtype, ar, rc in rows
    ]
    scored.sort(key=lambda x: x[-1], reverse=True)
    return scored[:count]


def get_top_rated(count: int = 10, session=None, media_type: str | None = None) -> list:
    """Try Redis first; if empty or Redis down, compute from DB. We always return the same
    shape: (id, title, release_year, creator, count, genre, type, score) so the CLI
    can render one table either way."""
    key = _cache_key(media_type)
    try:
        results = redis_client.zrevrange(key, 0, count - 1, withscores=True)
    except Exception:
        results = []
    if not results and session is not None:
        rows = get_top_rated_from_db(session, count, media_type)
        return [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in rows]
    if not results:
        return []
    # Redis gives us (member, score) with member = "Title::id"; parse and load Media rows to fill in the rest.
    parsed = []
    for member, score in results:
        s = str(member)
        if "::" in s:
            parts = s.split("::", 1)
            title_part, id_part = parts[0], parts[1]
            try:
                mid = int(id_part)
                parsed.append((mid, title_part, score))
            except ValueError:
                continue
        else:
            continue
    if not parsed and session is not None:
        return get_top_rated_from_db(session, count, media_type)
    if not parsed:
        return []
    ids = [p[0] for p in parsed]
    media_by_id = {m.id: m for m in session.query(Media).filter(Media.id.in_(ids)).all()} if session else {}
    out = []
    for mid, title_part, score in parsed:
        m = media_by_id.get(mid)
        if m:
            out.append((m.id, m.title, m.release_year, m.creator, m.count, m.genre, m.type, score))
        else:
            out.append((mid, title_part, None, None, None, None, None, score))
    return out[:count]


def build_full_cache(session):
    # Used after seeding or when Redis was wiped; recomputes every media's score and fills the sorted sets.
    all_media = session.query(Media).all()
    for media in all_media:
        recompute_top_rated(session, media.id)