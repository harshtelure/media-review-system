"""Simple user model: we're not doing auth here, just an ID and username so we can
attach reviews and favorites to someone. I kept it minimal on purpose."""
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from config.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # So we can do user.reviews from the ORM instead of manual joins.
    reviews = relationship("Review", back_populates="user")

    def __repr__(self):
        return f"<User id={self.id} username={self.username!r}>"
