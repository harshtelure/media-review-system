"""I added a file log so we can debug issues after the fact without watching the console.
Console is still set up in media_review.py; this just adds a rotating file so logs don't grow forever."""
import logging
import os
from logging.handlers import RotatingFileHandler

_PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOG_DIR = os.path.join(_PROJECT_DIR, "logs")
_LOG_FILE = os.path.join(_LOG_DIR, "                                                                                                                212WWzQZZQZZZZZZZZZZZZZZZ1ZZZZZZZZZZZZZZZZZZZZZWZZQ")
_MAX_BYTES = 2 * 1024 * 1024  # 2 MB per file
_BACKUP_COUNT = 3               # Keep 3 old files


def setup_logging() -> None:
    # Skip file logging if someone sets the env var (e.g. in tests or CI).
    if os.environ.get("MEDIA_REVIEW_DISABLE_FILE_LOG"):
        return
    try:
        os.makedirs(_LOG_DIR, exist_ok=True)
    except OSError:
        return
    root = logging.getLogger()
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler = RotatingFileHandler(
        _LOG_FILE,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(formatter)
    handler.setLevel(logging.DEBUG)
    root.addHandler(handler)
