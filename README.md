# Media Review System

CLI for managing media (songs, movies, shows), reviews, favorites, recommendations, and notifications. Built with Python, SQLAlchemy, Redis, and Rich. No login; user is specified via `--user-id`.

## Architecture

```
media_review_system/
├── media_review.py          # CLI entry point (argparse + Rich)
├── config/                  # Database, Redis, logging
│   ├── db.py                # SQLAlchemy engine, session, init_db
│   ├── redis_client.py      # Redis connection
│   └── logging_config.py   # Rotating file log (optional)
├── models/                  # SQLAlchemy ORM models
│   ├── media.py             # Media (single table, type = song/movie/show)
│   ├── user.py              # User
│   ├── review.py            # Review (one per user per media)
│   ├── favorite.py          # Favorite (user + media composite PK)
│   ├── enums.py             # MediaType enum, RATING_MIN/MAX, YEAR bounds
│   └── validators.py        # Centralized input validation
├── factory/                 # Factory design pattern
│   └── media_factory.py     # MediaFactory with type-specific creators
├── observer/                # Observer design pattern
│   ├── base.py              # Abstract Observer ABC + Subject
│   ├── review_observer.py   # ReviewSubject singleton, notify_review_added()
│   ├── notification_observer.py  # Push to Redis on review (favorites + media list)
│   └── cache_observer.py    # Recompute top-rated, invalidate recommend cache
├── services/                # Business logic layer
│   ├── media_service.py     # CRUD for media items
│   ├── user_service.py      # Add user, ensure_user_exists
│   ├── review_service.py    # Add/query reviews (fires observer events)
│   ├── recommendation_service.py  # Genre-based recommendations + Redis cache
│   ├── notification_service.py    # Get/flush notifications from Redis
│   └── favorite_service.py  # Manage user favorites
├── cache/                   # Redis caching layer
│   ├── top_rated_cache.py   # Bayesian-weighted top-rated sorted set
│   └── recommendations.py   # Per-user recommendation cache (TTL)
├── workers/                 # Background processing
│   └── bulk_review_worker.py  # Multithreaded CSV bulk importer
├── seeder/                  # Data seeding
│   ├── faker_seeder.py      # Seed DB with Faker-generated data
│   └── rebuild_cache.py     # Rebuild Redis top-rated from DB
├── scripts/                 # Utility scripts
│   ├── generate_csv.py      # Generate bulk review CSV for testing
│   └── reset_db.py          # Drop and recreate all tables
└── tests/                   # pytest test suite
```

## Design Patterns

### Factory Pattern

`MediaFactory` uses abstract creator subclasses (`_SongCreator`, `_MovieCreator`,
`_ShowCreator`) that each enforce type-specific required fields before
constructing the ORM object.

### Observer Pattern

An ABC-based `Observer` interface (`observer/base.py`) defines the `update()`
contract. A `Subject` class maintains a list of observers and broadcasts events.
Concrete observers:

- **NotificationObserver** — notifies users who have the reviewed media in favorites (except the reviewer); pushes to Redis per-user and per-media lists
- **CacheObserver** — recomputes top-rated scores and invalidates recommendation cache for the reviewer

The `review_service` fires events through the `ReviewSubject` singleton instead
of hardcoding calls to specific subsystems.

### Multithreading

`bulk_review_worker.py` uses `concurrent.futures.ThreadPoolExecutor` to process
CSV batches in parallel. Each thread gets its own SQLAlchemy session for
thread-safety with SQLite WAL mode.

## Prerequisites

- **Python 3.10+**
- **Redis** (for caching; the CLI works without it but top-rated/recommendations will fail)
- **uv** (recommended) or pip

## Quick start (present / verify from scratch)

Run these in order from the project root. On Windows use PowerShell; Redis can be WSL, Docker, or a Windows Redis build.

```bash
# 1. Go to project
cd media_review_system

# 2. Install dependencies
uv sync
# or: pip install sqlalchemy redis faker rich pytest

# 3. Start Redis (separate terminal, or skip if Redis is already running)
#    Windows/Docker: docker run -p 6379:6379 redis
#    WSL/Linux:      redis-server

# 4. Create DB and seed data
uv run python media_review.py --init-db
uv run python -m seeder.faker_seeder

# 5. Rebuild Redis cache (needed for --top-rated and --recommend)
uv run python -m seeder.rebuild_cache
```

**Check that it works:**

```bash
# List media
uv run python media_review.py --list

# Search
uv run python media_review.py --search "love" --type song

# Add a review (user 1 must exist from seeder)
uv run python media_review.py --user-id 1 --review 1 8.5 "Great track"

# Top rated (requires Redis)
uv run python media_review.py --top-rated

# Recommendations for user 1 (requires Redis)
uv run python media_review.py --user-id 1 --recommend

# Notifications for user 1
uv run python media_review.py --user-id 1 --notification
```

**Run tests (no Redis required; uses FakeRedis):**

```bash
uv run python -m pytest tests/ -v
```

## Setup (reference)

```bash
# Create/update DB schema (run once at setup or when schema changes)
uv run python media_review.py --init-db

# Seed data
uv run python -m seeder.faker_seeder

# Rebuild Redis cache
uv run python -m seeder.rebuild_cache
```

## Usage

```bash
# List all media
uv run python media_review.py --list

# Filter by type
uv run python media_review.py --list --type song

# Search by title
uv run python media_review.py --search "love"

# Show single media by ID (type-specific details: duration / episodes / times listened)
uv run python media_review.py --media 1

# Add media
uv run python media_review.py --add-song "My Song" "Pop" "Artist Name" 2024
uv run python media_review.py --add-movie "My Movie" "Drama" "Director" 120 2023
uv run python media_review.py --add-show "My Show" "Comedy" "Creator" 10 2024

# Create a user (required before reviewing/favorites/recommendations)
uv run python media_review.py --add-user "johndoe"

# Add a review (requires --user-id)
uv run python media_review.py --user-id 1 --review 1 8.5 "Great song!"

# Bulk insert reviews from CSV
uv run python media_review.py --bulk-review bulk_reviews.csv

# Add to favorites
uv run python media_review.py --user-id 1 --add-favorite 1

# Get recommendations
uv run python media_review.py --user-id 1 --recommend

# View top rated
uv run python media_review.py --top-rated

# View notifications
uv run python media_review.py --user-id 1 --notification
uv run python media_review.py --notification 1   # by media ID
```

## Running Tests

```bash
uv run python -m pytest tests/ -v
```

Tests use an in-memory SQLite DB and a fake Redis (FakeRedis); no real Redis server is required.

## CSV Format for Bulk Reviews

```csv
user_id,media_id,rating,comment
1,1,8.5,Great song
2,3,7.0,Decent movie
```

Generate a test CSV (run from project root; seed users and media first):

```bash
uv run python scripts/generate_csv.py

## Tech Stack

| Component   | Technology                     |
| ----------- | ------------------------------ |
| Language    | Python 3.10+                   |
| ORM         | SQLAlchemy 2.0                 |
| Database    | SQLite (WAL mode)              |
| Cache       | Redis                          |
| CLI         | argparse + Rich                |
| Testing     | pytest                         |
| Seeding     | Faker                          |
| Concurrency | threading + ThreadPoolExecutor |




