"""I went with a single table for all media types (song, movie, show) instead of
one table per type. The "type" column tells us which it is, and we reuse
"creator" (artist/director/creator) and "count" (duration/times_listened/episodes)
so we don't need a bunch of nullable columns per type."""
from sqlalchemy import Column, Integer, String, DateTime, Enum
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from config.db import Base
from models.enums import MediaType


class Media(Base):
    __tablename__ = "media"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    title          = Column(String(200), nullable=False)
    genre          = Column(String(100))
    type           = Column(
        Enum(MediaType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    release_year   = Column(Integer, nullable=True)
    created_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # One field for "who made it": artist (song), director (movie), creator (show).
    creator        = Column(String(200))

    # One field for the type-specific number: duration (movie), times listened (song), episodes (show).
    count          = Column(Integer, nullable=True)

    reviews   = relationship("Review", back_populates="media")
    favorites = relationship("Favorite", back_populates="media")
