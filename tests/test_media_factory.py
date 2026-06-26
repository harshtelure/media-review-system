"""Tests for MediaFactory (type dispatch, validation)."""
import pytest
from factory.media_factory import MediaFactory
from models.validators import validate_release_year
from models.media import Media
from models.enums import MediaType, YEAR_MIN, YEAR_MAX


class TestMediaFactory:
    def test_create_song(self):
        m = MediaFactory.create(MediaType.SONG, title="MySong", genre="Pop", artist="A")
        assert isinstance(m, Media)
        assert m.type == MediaType.SONG
        assert m.creator == "A"

    def test_create_movie(self):
        m = MediaFactory.create(MediaType.MOVIE, title="MyMovie", genre="Drama", director="D")
        assert isinstance(m, Media)
        assert m.type == MediaType.MOVIE
        assert m.creator == "D"

    def test_create_show(self):
        m = MediaFactory.create(MediaType.SHOW, title="MyShow", genre="Comedy", creator="C", episodes=10)
        assert isinstance(m, Media)
        assert m.type == MediaType.SHOW
        assert m.creator == "C"

    def test_create_from_string(self):
        m = MediaFactory.create("song", title="StrSong", genre="Rock", artist="B")
        assert isinstance(m, Media)
        assert m.type == MediaType.SONG

    def test_invalid_type_raises(self):
        with pytest.raises(ValueError, match="Unknown media type"):
            MediaFactory.create("invalid", title="x", genre="Pop")

    def test_release_year_valid(self):
        m = MediaFactory.create(MediaType.SONG, title="Song", genre="Pop", artist="A", release_year=2020)
        assert m.release_year == 2020

    def test_release_year_invalid(self):
        with pytest.raises(ValueError, match="release_year must be"):
            MediaFactory.create(MediaType.SONG, title="Song", genre="Pop", artist="A", release_year=1800)

    def test_empty_title_raises(self):
        with pytest.raises(ValueError, match="title must be a non-empty string"):
            MediaFactory.create(MediaType.SONG, title="", genre="Pop", artist="A")

    def test_whitespace_title_raises(self):
        with pytest.raises(ValueError, match="title must be a non-empty string"):
            MediaFactory.create(MediaType.MOVIE, title="   ", genre="Drama", director="D")


class TestFactoryTypeValidation:
    """Verify that type-specific required fields are enforced."""

    def test_song_requires_artist(self):
        with pytest.raises(ValueError, match="Song requires 'artist'"):
            MediaFactory.create("song", title="NoArtist", genre="Pop")

    def test_movie_requires_director(self):
        with pytest.raises(ValueError, match="Movie requires 'director'"):
            MediaFactory.create("movie", title="NoDir", genre="Drama")

    def test_show_requires_creator(self):
        with pytest.raises(ValueError, match="Show requires 'creator'"):
            MediaFactory.create("show", title="NoCr", genre="Comedy")


class TestValidateReleaseYear:
    def test_none(self):
        assert validate_release_year(None) is None

    def test_valid(self):
        assert validate_release_year(2000) == 2000

    def test_min_boundary(self):
        assert validate_release_year(YEAR_MIN) == YEAR_MIN

    def test_max_boundary(self):
        assert validate_release_year(YEAR_MAX) == YEAR_MAX

    def test_below_min(self):
        with pytest.raises(ValueError, match="release_year must be"):
            validate_release_year(YEAR_MIN - 1)

    def test_above_max(self):
        with pytest.raises(ValueError, match="release_year must be"):
            validate_release_year(YEAR_MAX + 1)
