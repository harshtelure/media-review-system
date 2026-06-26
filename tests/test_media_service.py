"""Tests for media service (get_all, search, get_by_id, create_media)."""
import pytest
from models.media import Media
from models.enums import MediaType
from services import media_service


@pytest.fixture
def db_session(session):
    session.add(Media(title="A Song", genre="Pop", type=MediaType.SONG, creator="X", release_year=2020, count=0))
    session.add(Media(title="A Movie", genre="Drama", type=MediaType.MOVIE, creator="Y", release_year=2021, count=90))
    session.add(Media(title="A Show", genre="Comedy", type=MediaType.SHOW, creator="Z", count=10, release_year=2022))
    session.commit()
    return session


class TestGetAll:
    def test_returns_all(self, db_session):
        results = media_service.get_all(db_session)
        assert len(results) == 3

    def test_filter_by_type(self, db_session):
        results = media_service.get_all(db_session, media_type="song")
        assert len(results) == 1
        assert results[0].type == MediaType.SONG

    def test_filter_invalid_type_raises(self, db_session):
        with pytest.raises(ValueError, match="Invalid media_type"):
            media_service.get_all(db_session, media_type="invalid")


class TestSearch:
    def test_by_title(self, db_session):
        results = media_service.search(db_session, title_term="Song")
        assert len(results) == 1
        assert results[0].title == "A Song"

    def test_by_title_case_insensitive(self, db_session):
        results = media_service.search(db_session, title_term="a song")
        assert len(results) == 1

    def test_by_type(self, db_session):
        results = media_service.search(db_session, media_type="movie")
        assert len(results) == 1
        assert results[0].type == MediaType.MOVIE

    def test_title_and_type(self, db_session):
        results = media_service.search(db_session, title_term="A", media_type="show")
        assert len(results) == 1
        assert results[0].title == "A Show"

    def test_invalid_type_raises(self, db_session):
        with pytest.raises(ValueError, match="Invalid media_type"):
            media_service.search(db_session, media_type="invalid")

    def test_no_criteria_raises(self, db_session):
        with pytest.raises(ValueError, match="Provide at least"):
            media_service.search(db_session)

    def test_empty_title_no_type_raises(self, db_session):
        with pytest.raises(ValueError, match="Provide at least"):
            media_service.search(db_session, title_term="   ")

    def test_no_results(self, db_session):
        results = media_service.search(db_session, title_term="nonexistent")
        assert results == []


class TestGetById:
    def test_existing(self, db_session):
        all_media = media_service.get_all(db_session)
        m = media_service.get_by_id(db_session, all_media[0].id)
        assert m is not None

    def test_not_found(self, db_session):
        assert media_service.get_by_id(db_session, 99999) is None


class TestCreateMedia:
    def test_create_song(self, session):
        m = media_service.create_media(session, "song", title="New Song", genre="Rock", artist="B")
        assert m.id is not None
        assert m.title == "New Song"
        assert m.type == MediaType.SONG

    def test_create_movie(self, session):
        m = media_service.create_media(
            session, "movie", title="New Movie", genre="Action",
            director="Dir", duration=120, release_year=2024,
        )
        assert m.id is not None
        assert m.type == MediaType.MOVIE
        assert m.release_year == 2024

    def test_create_show(self, session):
        m = media_service.create_media(
            session, "show", title="New Show", genre="Sci-Fi",
            creator="Cr", episodes=8, release_year=2023,
        )
        assert m.id is not None
        assert m.type == MediaType.SHOW

    def test_invalid_type_raises(self, session):
        with pytest.raises(ValueError, match="Unknown media type"):
            media_service.create_media(session, "invalid", title="X", genre="Y")

    def test_empty_title_raises(self, session):
        with pytest.raises(ValueError, match="title must be a non-empty string"):
            media_service.create_media(session, "song", title="", genre="Pop", artist="A")

    def test_invalid_year_raises(self, session):
        with pytest.raises(ValueError, match="release_year must be"):
            media_service.create_media(
                session, "movie", title="X", genre="Y",
                director="D", duration=90, release_year=1800,
            )
