"""Concurrency tests: verify thread-safety of bulk review processing."""
import csv
import os
import tempfile
import threading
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
    db_path = tmp_path / "test_conc.db"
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

    for i in range(1, 351):
        session.add(User(username=f"concuser{i}"))
    for i in range(1, 11):
        session.add(Media(title=f"ConcSong{i}", genre="Pop", type=MediaType.SONG, creator=f"A{i}", count=0))
    session.commit()

    yield eng, _Ses, session

    session.close()
    Base.metadata.drop_all(eng)


def _make_csv(media_ids: list[int], user_start: int, count: int) -> str:
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["user_id", "media_id", "rating", "comment"])
        writer.writeheader()
        for i in range(count):
            writer.writerow({
                "user_id": str(user_start + i),
                "media_id": str(media_ids[i % len(media_ids)]),
                "rating": "7.0",
                "comment": f"Review {user_start + i}",
            })
    return path


class TestConcurrentBulkInserts:
    def test_parallel_bulk_inserts_no_data_corruption(self, file_db, mock_redis):
        """Simulate two concurrent bulk inserts (like two CLI terminals)."""
        eng, _Ses, session = file_db
        media_ids = [m.id for m in session.query(Media).all()]

        path_a = _make_csv(media_ids, user_start=100, count=20)
        path_b = _make_csv(media_ids, user_start=200, count=20)

        errors = []

        def run_bulk(filepath):
            try:
                with patch("workers.bulk_review_worker.Session", _Ses), patch("config.db.Session", _Ses), patch("observer.cache_observer.Session", _Ses), patch("observer.notification_observer.Session", _Ses):
                    from workers.bulk_review_worker import bulk_insert_from_csv
                    bulk_insert_from_csv(filepath, batch_size=5, max_workers=2)
            except Exception as exc:
                errors.append(exc)

        t1 = threading.Thread(target=run_bulk, args=(path_a,))
        t2 = threading.Thread(target=run_bulk, args=(path_b,))
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        os.unlink(path_a)
        os.unlink(path_b)

        fresh = _Ses()
        reviews = fresh.query(Review).all()
        fresh.close()
        assert len(reviews) == 40, f"Expected 40 reviews, got {len(reviews)}"
        assert len(errors) == 0, f"Errors during concurrent inserts: {errors}"

    def test_thread_pool_processes_all_batches(self, file_db, mock_redis):
        """Verify ThreadPoolExecutor processes multiple batches correctly."""
        eng, _Ses, session = file_db
        media_ids = [m.id for m in session.query(Media).all()]
        path = _make_csv(media_ids, user_start=300, count=50)

        try:
            with patch("workers.bulk_review_worker.Session", _Ses), patch("config.db.Session", _Ses), patch("observer.cache_observer.Session", _Ses), patch("observer.notification_observer.Session", _Ses):
                from workers.bulk_review_worker import bulk_insert_from_csv
                bulk_insert_from_csv(path, batch_size=10, max_workers=4)

            fresh = _Ses()
            reviews = fresh.query(Review).all()
            fresh.close()
            assert len(reviews) == 50
        finally:
            os.unlink(path)
