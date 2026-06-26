"""Seed the DB with fake users, media, reviews, and favorites so we can try the app
without manual data. I use Faker for names/titles and random choices for types and
genres. At the end we build the Redis top-rated cache so --top-rated works right away."""
import random
from datetime import datetime, timedelta, timezone
from faker import Faker
from config.db import Session, init_db
from factory.media_factory import MediaFactory
from models.user import User
from models.review import Review
from models.favorite import Favorite
from models.enums import MediaType, CONCRETE_MEDIA_TYPES, RATING_MIN, RATING_MAX
from cache.top_rated_cache import build_full_cache

fake = Faker()

# I kept song genres separate from movie/show so the data looks a bit more realistic.
SONG_GENRES = ["Pop", "Rock", "Jazz", "Electronic", "Hip-Hop", "Classical", "Country", "R&B"]
MOVIE_SHOW_GENRES = ["Drama", "Comedy", "Thriller", "Sci-Fi", "Romance", "Action", "Horror", "Documentary"]


def seed_users(session, count=10) -> list:
    users = []
    for i in range(1, count + 1):
        u = User(username=fake.user_name() + str(i))
        session.add(u)
        users.append(u)
    session.commit()
    return users


def seed_media(session, count=30) -> list:
    media_list = []
    current_year = datetime.now().year
    for _ in range(count):
        media_type = random.choice(CONCRETE_MEDIA_TYPES)
        genre = random.choice(SONG_GENRES) if media_type == MediaType.SONG else random.choice(MOVIE_SHOW_GENRES)
        release_year = random.randint(1950, current_year)

        # Factory expects different kwargs per type (artist/director/creator, duration/episodes/times_listened).
        kwargs = {
            'title': fake.catch_phrase(),
            'genre': genre,
            'release_year': release_year,
        }

        if media_type == MediaType.SONG:
            kwargs.update({'artist': fake.name(), 'times_listened': random.randint(100, 100000)})
        elif media_type == MediaType.MOVIE:
            kwargs.update({'director': fake.name(), 'duration': random.randint(80, 180)})
        else:
            kwargs.update({'creator': fake.name(), 'episodes': random.randint(6, 50)})

        media = MediaFactory.create(media_type, **kwargs)
        session.add(media)
        media_list.append(media)

    session.commit()
    return media_list


def seed_reviews(session, media_list, user_ids: list, count=100):
    possible_pairs = [(uid, m.id) for uid in user_ids for m in media_list]
    chosen = random.sample(possible_pairs, min(count, len(possible_pairs)))
    # Spread created_at over last 5 years so top-rated (which uses recent reviews) has data.
    for user_id, media_id in chosen:
        days_ago = random.randint(0, 5 * 365)
        session.add(Review(
            user_id=user_id,
            media_id=media_id,
            rating=round(random.uniform(RATING_MIN, RATING_MAX), 1),
            comment=fake.sentence(nb_words=12),
            created_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        ))
    session.commit()


def seed_favorites(session, media_list, user_ids: list):
    seen = set()
    for uid in user_ids:
        favorites = random.sample(media_list, k=min(random.randint(3, 5), len(media_list)))
        for media in favorites:
            pair = (uid, media.id)
            if pair not in seen:
                fav = Favorite(user_id=uid, media_id=media.id)
                session.add(fav)
                seen.add(pair)
    session.commit()


def run():
    init_db()
    session = Session()

    print("Seeding users...")
    users = seed_users(session, count=10)
    user_ids = [u.id for u in users]

    print("Seeding media...")
    media_list = seed_media(session, count=30)

    print("Seeding reviews...")
    seed_reviews(session, media_list, user_ids, count=150)

    print("Seeding favorites...")
    seed_favorites(session, media_list, user_ids)

    print("Building Redis top-rated cache...")
    try:
        build_full_cache(session)
    except Exception as e:
        print(f"Warning: Redis cache not built ({e}). Start Redis to enable top-rated cache.")

    session.close()
    print("Seeding complete.")


if __name__ == '__main__':
    run()
