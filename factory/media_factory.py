"""I used a factory so adding a new media type is just a new creator class + one dict entry.
Each type knows its own required fields (artist, director, etc.) and maps them to the
shared Media columns (creator, count). That way the service just calls MediaFactory.create(type, **kwargs)."""
import logging
from abc import ABC, abstractmethod
from models.media import Media
from models.enums import MediaType
from models.validators import (
    validate_release_year,
    validate_non_empty_string,
    validate_positive_int,
)

log = logging.getLogger(__name__)


class _MediaCreator(ABC):
    @abstractmethod
    def _validate_and_build(self, **kwargs) -> Media:
        pass

    def create(self, **kwargs) -> Media:
        # Common validation first so every type gets title and release_year checked.
        title = kwargs.get("title")
        if title is not None:
            kwargs["title"] = validate_non_empty_string(title, "title", max_length=200)
        release_year = kwargs.get("release_year")
        if release_year is not None:
            kwargs["release_year"] = validate_release_year(release_year)
        return self._validate_and_build(**kwargs)


class _SongCreator(_MediaCreator):
    def _validate_and_build(self, **kwargs) -> Media:
        # Song needs artist -> creator, and optionally times_listened -> count.
        artist = kwargs.get("artist")
        if not artist:
            raise ValueError("Song requires 'artist'")
        kwargs["creator"] = validate_non_empty_string(artist, "artist", max_length=200)
        kwargs["type"] = MediaType.SONG
        times = kwargs.pop("times_listened", None)
        if times is not None:
            kwargs["count"] = validate_positive_int(times, "times_listened")
        else:
            kwargs["count"] = 0
        # Remove type-specific keys so Media() doesn't get unexpected args.
        kwargs.pop("artist", None)
        kwargs.pop("director", None)
        kwargs.pop("duration", None)
        kwargs.pop("episodes", None)
        return Media(**kwargs)


class _MovieCreator(_MediaCreator):
    def _validate_and_build(self, **kwargs) -> Media:
        # Movie needs director -> creator, duration (minutes) -> count.
        director = kwargs.get("director")
        if not director:
            raise ValueError("Movie requires 'director'")
        kwargs["creator"] = validate_non_empty_string(director, "director", max_length=200)
        kwargs["type"] = MediaType.MOVIE
        duration = kwargs.pop("duration", None)
        if duration is not None:
            kwargs["count"] = validate_positive_int(duration, "duration")
        kwargs.pop("artist", None)
        kwargs.pop("director", None)
        kwargs.pop("times_listened", None)
        kwargs.pop("episodes", None)
        return Media(**kwargs)


class _ShowCreator(_MediaCreator):
    def _validate_and_build(self, **kwargs) -> Media:
        # Show uses "creator" (showrunner) and episodes -> count.
        creator_val = kwargs.get("creator")
        if not creator_val:
            raise ValueError("Show requires 'creator'")
        kwargs["creator"] = validate_non_empty_string(creator_val, "creator", max_length=200)
        kwargs["type"] = MediaType.SHOW
        episodes = kwargs.pop("episodes", None)
        if episodes is not None:
            kwargs["count"] = validate_positive_int(episodes, "episodes")
        kwargs.pop("artist", None)
        kwargs.pop("director", None)
        kwargs.pop("duration", None)
        kwargs.pop("times_listened", None)
        return Media(**kwargs)


_CREATORS: dict[str, _MediaCreator] = {
    MediaType.SONG.value: _SongCreator(),
    MediaType.MOVIE.value: _MovieCreator(),
    MediaType.SHOW.value: _ShowCreator(),
}


class MediaFactory:
    @staticmethod
    def create(media_type, **kwargs) -> Media:
        # Accept string or enum so callers can pass either.
        if isinstance(media_type, MediaType):
            mt = media_type
        else:
            try:
                mt = MediaType(str(media_type).lower())
            except ValueError:
                raise ValueError(
                    f"Unknown media type '{media_type}'. Valid: {', '.join(MediaType.values())}"
                )
        creator = _CREATORS.get(mt.value)
        if creator is None:
            raise ValueError(
                f"Unknown media type '{media_type}'. Valid: {', '.join(MediaType.values())}"
            )
        log.info("Creating %s: %s", mt.value, kwargs.get("title", "?"))
        return creator.create(**kwargs)
