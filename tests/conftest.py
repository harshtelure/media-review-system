"""Pytest fixtures: in-memory DB, session, and Redis mock.

Tests assume Redis is mocked: redis_client is replaced with FakeRedis via
monkeypatch (mock_redis). No real Redis connection is required to run tests.
File logging to logs/media_review.log is disabled during tests.
"""
import os
os.environ.setdefault("MEDIA_REVIEW_DISABLE_FILE_LOG", "1")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config.db import Base

from models.user import User  # noqa: F401
from models.media import Media  # noqa: F401
from models.review import Review  # noqa: F401
from models.favorite import Favorite  # noqa: F401
TEST_DATABASE_URL = "sqlite:///:memory:"


class FakeRedis:
    """In-memory stand-in for redis.Redis with sorted-set, set, and list support."""

    def __init__(self):
        self._data: dict = {}
        self._sorted_sets: dict[str, dict[str, float]] = {}
        self._sets: dict[str, set] = {}
        self._lists: dict[str, list] = {}

    # --- sorted sets ---
    def zadd(self, key, mapping, **kw):
        if key not in self._sorted_sets:
            self._sorted_sets[key] = {}
        self._sorted_sets[key].update(mapping)

    def zrevrange(self, key, start, stop, withscores=False):
        ss = self._sorted_sets.get(key, {})
        items = sorted(ss.items(), key=lambda x: x[1], reverse=True)
        sliced = items[start : stop + 1]
        if withscores:
            return sliced
        return [member for member, _ in sliced]

    # --- lists ---
    def rpush(self, key: str, *values) -> int:
        if key not in self._lists:
            self._lists[key] = []
        for v in values:
            self._lists[key].append(v)
        return len(self._lists[key])

    def lrange(self, key: str, start: int, end: int):
        lst = self._lists.get(key, [])
        if end == -1:
            end = len(lst) - 1
        return lst[start : end + 1]

    # --- strings ---
    def get(self, key):
        return self._data.get(key)

    def set(self, key, value, **kwargs):
        self._data[key] = value

    def setex(self, key, ttl, value):
        self._data[key] = value

    def delete(self, *keys):
        for k in keys:
            self._data.pop(k, None)
            self._sets.pop(k, None)
            self._lists.pop(k, None)

    def sadd(self, key: str, *values) -> int:
        if key not in self._sets:
            self._sets[key] = set()
        n = 0
        for v in values:
            if v not in self._sets[key]:
                self._sets[key].add(v)
                n += 1
        return n

    def smembers(self, key: str):
        return self._sets.get(key, set())

    def ping(self):
        return True


@pytest.fixture(scope="function")
def engine():
    e = create_engine(TEST_DATABASE_URL, echo=False)
    Base.metadata.create_all(e)
    yield e
    Base.metadata.drop_all(e)


@pytest.fixture
def session(engine):
    _Session = sessionmaker(bind=engine)
    s = _Session()
    yield s
    s.close()


@pytest.fixture
def user(session):
    """Create a single user for tests that need one user."""
    u = User(username="testuser")
    session.add(u)
    session.commit()
    return u


@pytest.fixture
def users(session):
    """Create two users for tests that need USER_A and USER_B."""
    u1 = User(username="user_a")
    u2 = User(username="user_b")
    session.add_all([u1, u2])
    session.commit()
    return (u1, u2)


@pytest.fixture(autouse=True)
def mock_redis(monkeypatch):
    """Globally replace redis_client in all modules that touch Redis."""
    fake = FakeRedis()
    monkeypatch.setattr("cache.top_rated_cache.redis_client", fake)
    monkeypatch.setattr("cache.recommendations.redis_client", fake)
    monkeypatch.setattr("config.redis_client.redis_client", fake)
    return fake


@pytest.fixture(autouse=True)
def patch_db_session_for_observer(engine, monkeypatch):
    """Ensure observers use the test engine; they import Session at module load so patch at use site."""
    from sqlalchemy.orm import sessionmaker
    test_session_factory = sessionmaker(bind=engine)
    monkeypatch.setattr("config.db.Session", test_session_factory)
    monkeypatch.setattr("observer.cache_observer.Session", test_session_factory)
    monkeypatch.setattr("observer.notification_observer.Session", test_session_factory)
