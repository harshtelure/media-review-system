"""One review per user per media: if the same user reviews the same item again,
we update the existing row instead of creating a duplicate. The unique constraint
enforces that at the DB level."""
from sqlalchemy import Column, Integer, Float, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from config.db import Base


class Review(Base):
    __tablename__ = "reviews"
    # So each user can only have one review per media; we handle "edit" by updating this row.
    __table_args__ = (UniqueConstraint("user_id", "media_id", name="uq_review_user_media"),)

    id         = Column(Integer, primary_key=True, autoincrement=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    media_id   = Column(Integer, ForeignKey("media.id"), nullable=False)
    rating     = Column(Float, nullable=False)
    comment    = Column(String(500), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="reviews")
    media = relationship("Media", back_populates="reviews")

    def __repr__(self):
        return f"<Review user_id={self.user_id} media_id={self.media_id} rating={self.rating}>"
