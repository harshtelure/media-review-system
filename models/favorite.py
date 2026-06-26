"""Favorites are just user+media pairs. I used a composite primary key so we can't
accidentally insert the same favorite twice, and we don't need a separate id column."""
from sqlalchemy import Column, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from config.db import Base


class Favorite(Base):
    __tablename__ = 'favorites'

    user_id    = Column(Integer, ForeignKey("users.id"), primary_key=True)
    media_id   = Column(Integer, ForeignKey("media.id"), primary_key=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    media = relationship('Media', back_populates='favorites')
