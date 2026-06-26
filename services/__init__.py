"""Re-export service modules so the CLI can do "from services import media_service" etc.
I like having one place that defines what "the services" are."""
from services import (
    media_service,
    review_service,
    recommendation_service,
    notification_service,
    favorite_service,
    user_service,
)

__all__ = [
    "media_service",
    "review_service",
    "recommendation_service",
    "notification_service",
    "favorite_service",
    "user_service",
]
