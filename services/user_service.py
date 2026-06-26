"""User creation and lookup. ensure_user_exists is used before review/favorite/recommend
so we fail fast with a clear message if someone passes a bad --user-id."""
import logging
from models.user import User
from models.validators import validate_non_empty_string

log = logging.getLogger(__name__)


def add_user(session, username: str) -> User:
    username = validate_non_empty_string(username.strip(), "username")
    user = User(username=username)
    session.add(user)
    session.commit()
    log.info("User created: id=%d username=%r", user.id, user.username)
    return user


def get_user(session, user_id: int) -> User | None:
    return session.query(User).filter(User.id == user_id).first()


def ensure_user_exists(session, user_id: int) -> None:
    # Used by review, favorite, recommend so we don't insert orphan references.
    if get_user(session, user_id) is None:
        raise ValueError(f"User id {user_id} not found. Create the user with --add-user USERNAME first.")
