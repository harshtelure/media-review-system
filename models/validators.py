"""I put all validation in one module so we use the same rules everywhere
(CLI, bulk import, services). That way we don't have different behavior in different places."""
import logging
from models.enums import RATING_MIN, RATING_MAX, YEAR_MIN, YEAR_MAX

log = logging.getLogger(__name__)


def validate_rating(rating) -> float:
    # Accept int or float from CLI/CSV, then clamp to our scale.
    try:
        rating = float(rating)
    except (TypeError, ValueError):
        raise ValueError(f"Rating must be a number, got {rating!r}")
    if not (RATING_MIN <= rating <= RATING_MAX):
        raise ValueError(
            f"Rating must be between {RATING_MIN} and {RATING_MAX}, got {rating}"
        )
    return rating


def validate_release_year(year) -> int | None:
    # None or "unknown" is allowed so we can add media when we don't know the year.
    if year is None:
        return None
    try:
        year = int(year)
    except (TypeError, ValueError):
        raise ValueError(f"release_year must be an integer, got {year!r}")
    if not (YEAR_MIN <= year <= YEAR_MAX):
        raise ValueError(
            f"release_year must be {YEAR_MIN}-{YEAR_MAX}, got {year}"
        )
    return year


def validate_positive_int(value, name: str = "value") -> int:
    # Used for user_id, media_id, duration, episodes, etc. I pass name so error messages are clear.
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value}")
    return value


def validate_non_empty_string(value, name: str = "value", max_length: int | None = None) -> str:
    # Strip whitespace and optionally truncate so we don't blow column limits.
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    value = value.strip()
    if max_length and len(value) > max_length:
        value = value[:max_length]
    return value


def validate_comment(comment) -> str:
    # Comments can be missing; we store '' and cap at 500 chars to match the DB column.
    if comment is None:
        return ""
    if not isinstance(comment, str):
        raise ValueError(f"Comment must be a string, got {type(comment).__name__}")
    return comment.strip()[:500]
