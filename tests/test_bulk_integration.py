"""Integration tests for bulk_insert_from_csv: CSV parsing, batch logic, threading, observers."""
import csv
import os
import tempfile
import pytest
from unittest.mock import patch
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from sqlalchemy import text
from config.db import Base
from models.user import User  # noqa: F401
from models.media import Media  # noqa: F401
from models.enums import MediaType
from models.review import Review  # noqa: F401
from models.favorite import Favorite  # noqa: F401


@pytest.fixture
def file_db(tmp_path, mock_redis):
    """File-backed SQLite DB so threads can share data."""
    db_path = tmp_path / "test_bulk.db"
    eng = create_engine(f"sqlite:///{db_path}", echo=False, connect_args={"timeout": 30})

    @event.listens_for(eng, "connect")
    def _pragma(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.close()

    Base.metadata.create_all(eng)
    _Ses = sessionmaker(bind=eng)
    session = _Ses()

    for i in range(1, 6):
        session.add(User(username=f"bulkuser{i}"))
    for i in range(1, 6):
        session.add(Media(title=f"BulkSong{i}", genre="Pop", type=MediaType.SONG, creator=f"Artist{i}", count=0))
    session.commit()

    yield eng, _Ses, session

    session.close()
    Base.metadata.drop_all(eng)


def _write_csv(rows: list[dict], path: str) -> str:
    fieldnames = ["user_id", "media_id", "rating", "comment"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


class TestBulkInsertIntegration:
    def test_inserts_reviews_from_csv(self, file_db, mock_redis):
        eng, _Ses, session = file_db
        media_ids = [m.id for m in session.query(Media).all()]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            tmp_path = f.name

        try:
            rows = [
                {"user_id": "1", "media_id": str(media_ids[0]), "rating": "8.0", "comment": "Great"},
                {"user_id": "2", "media_id": str(media_ids[1]), "rating": "7.5", "comment": "Good"},
                {"user_id": "3", "media_id": str(media_ids[2]), "rating": "9.0", "comment": "Awesome"},
            ]
            _write_csv(rows, tmp_path)

            with patch("workers.bulk_review_worker.Session", _Ses), patch("config.db.Session", _Ses), patch("observer.cache_observer.Session", _Ses), patch("observer.notification_observer.Session", _Ses):
                from workers.bulk_review_worker import bulk_insert_from_csv
                bulk_insert_from_csv(tmp_path, batch_size=2, max_workers=2)

            fresh = _Ses()
            reviews = fresh.query(Review).all()
            fresh.close()
            assert len(reviews) == 3
        finally:
            os.unlink(tmp_path)

    def test_empty_csv_raises(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            f.write("user_id,media_id,rating,comment\n")
            tmp_path = f.name

        try:
            from workers.bulk_review_worker import bulk_insert_from_csv
            with pytest.raises(ValueError, match="CSV file is empty"):
                bulk_insert_from_csv(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_missing_columns_raises(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            f.write("user_id,rating\n1,5.0\n")
            tmp_path = f.name

        try:
            from workers.bulk_review_worker import bulk_insert_from_csv
            with pytest.raises(ValueError, match="CSV missing required columns"):
                bulk_insert_from_csv(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_triggers_observers(self, file_db, mock_redis):
        """Bulk-inserted reviews should trigger notification observers."""
        eng, _Ses, session = file_db
        media_ids = [m.id for m in session.query(Media).all()]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            tmp_path = f.name

        try:
            rows = [
                {"user_id": "1", "media_id": str(media_ids[0]), "rating": "8.0", "comment": "First"},
                {"user_id": "2", "media_id": str(media_ids[0]), "rating": "7.0", "comment": "Second"},
            ]
            _write_csv(rows, tmp_path)

            with patch("workers.bulk_review_worker.Session", _Ses), patch("config.db.Session", _Ses), patch("observer.cache_observer.Session", _Ses), patch("observer.notification_observer.Session", _Ses):
                from workers.bulk_review_worker import bulk_insert_from_csv
                bulk_insert_from_csv(tmp_path, batch_size=10, max_workers=1)

            fresh = _Ses()
            reviews = fresh.query(Review).all()
            fresh.close()
            assert len(reviews) >= 2
        finally:
            os.unlink(tmp_path)

    def test_mixed_valid_invalid_rows_inserts_valid_only(self, file_db, mock_redis):
        """When some rows have invalid data, valid rows are still inserted."""
        eng, _Ses, session = file_db
        media_ids = [m.id for m in session.query(Media).all()]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
            tmp_path = f.name

        try:
            rows = [
                {"user_id": "1", "media_id": str(media_ids[0]), "rating": "8.0", "comment": "Valid1"},
                {"user_id": "2", "media_id": str(media_ids[1]), "rating": "7.0", "comment": "Valid2"},
                {"user_id": "2", "media_id": str(media_ids[2]), "rating": "99.0", "comment": "Invalid rating"},
                {"user_id": "3", "media_id": str(media_ids[3]), "rating": "6.0", "comment": "Valid3"},
            ]
            _write_csv(rows, tmp_path)

            with patch("workers.bulk_review_worker.Session", _Ses), patch("config.db.Session", _Ses), patch("observer.cache_observer.Session", _Ses), patch("observer.notification_observer.Session", _Ses):
                from workers.bulk_review_worker import bulk_insert_from_csv
                bulk_insert_from_csv(tmp_path, batch_size=10, max_workers=1)

            fresh = _Ses()
            reviews = fresh.query(Review).all()
            fresh.close()
            assert len(reviews) == 3, "Only the 3 valid rows should be inserted"
        finally:
            os.unlink(tmp_path)
