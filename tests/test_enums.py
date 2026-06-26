"""Tests for enums and validation constants."""
import pytest
from models.enums import MediaType, CONCRETE_MEDIA_TYPES, RATING_MIN, RATING_MAX, YEAR_MIN, YEAR_MAX


def test_rating_bounds():
    assert RATING_MIN == 0.0
    assert RATING_MAX == 10.0


def test_year_bounds():
    assert YEAR_MIN == 1900
    assert YEAR_MAX == 2100


def test_media_type_values_exclude_base():
    vals = MediaType.values()
    assert set(vals) == {"song", "movie", "show"}
    assert "media" not in vals


def test_media_type_from_string():
    assert MediaType("song") == MediaType.SONG
    assert MediaType("movie") == MediaType.MOVIE
    assert MediaType("show") == MediaType.SHOW


def test_media_type_invalid_raises():
    with pytest.raises(ValueError):
        MediaType("invalid")


def test_concrete_media_types_constant():
    assert set(CONCRETE_MEDIA_TYPES) == {MediaType.SONG, MediaType.MOVIE, MediaType.SHOW}
    assert len(CONCRETE_MEDIA_TYPES) == 3


def test_media_type_is_str_subclass():
    assert isinstance(MediaType.SONG, str)
    assert MediaType.MOVIE.value == "movie"
