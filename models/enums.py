"""I keep all shared constants and enums in one place so the rest of the app
doesn't have magic numbers floating around. Makes it easy to change limits later."""
from enum import Enum

# Rating scale: we use 0–10 so we can support decimals (e.g. 7.5) and keep it simple.
RATING_MIN = 0.0
RATING_MAX = 10.0
# Year bounds for release_year so we don't accept nonsense like year 9999.
YEAR_MIN = 1900
YEAR_MAX = 2100


class MediaType(str, Enum):
    """I used str Enum so we can pass these directly to DB/APIs as strings."""
    MEDIA = "media"   # base/placeholder; actual types below
    SONG = "song"
    MOVIE = "movie"
    SHOW = "show"

    @classmethod
    def values(cls):
        # CLI and factory only need the concrete types, not "media".
        return [e.value for e in cls if e != cls.MEDIA]


# Handy tuple for "pick one of these" when seeding or filtering.
CONCRETE_MEDIA_TYPES = (MediaType.SONG, MediaType.MOVIE, MediaType.SHOW)
