"""Central place for the DB connection. I use SQLite by default so we can run
without installing a server; you can override with MEDIA_REVIEW_DATABASE_URL for Postgres etc."""
import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

_PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DB_PATH = os.path.join(_PROJECT_DIR, "media_review.db")
DATABASE_URL = os.environ.get("MEDIA_REVIEW_DATABASE_URL", f"sqlite:///{_DB_PATH}")

engine = create_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"timeout": 30},  # So concurrent writes don't fail immediately
    pool_pre_ping=True,            # Check connection is alive before use
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, connection_record):
    # WAL mode helps with concurrent reads/writes; busy_timeout avoids "database is locked" errors.
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()


Base = declarative_base()

Session = sessionmaker(bind=engine)


def init_db():
    # Import models so their tables are registered before create_all.
    from models.user import User  
    from models.media import Media
    from models.review import Review  
    from models.favorite import Favorite  
    Base.metadata.create_all(engine)
