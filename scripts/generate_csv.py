"""I wrote this script to create fake review data for testing the bulk import. It reads
media IDs from the DB and writes a CSV with user_id, media_id, rating, comment so
we can run --bulk-review on it. User IDs are random in a range (you need to seed users
first). Run from project root: uv run python scripts/generate_csv.py --rows 5000"""
import argparse
import csv
import os
import random
import sys
from pathlib import Path

# Ensure project root is on path when run as scripts/generate_csv.py
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from faker import Faker
from config.db import Session, init_db
from models.media import Media
from models.enums import RATING_MIN, RATING_MAX

fake = Faker()

# Pick user_id from this range; make sure you have at least 1–100 users when you seed.
USER_ID_RANGE = (1, 100)


def generate(row_count: int, output_path: str):
    init_db()
    session = Session()
    media_ids = [mid for (mid,) in session.query(Media.id).all()]
    session.close()

    if not media_ids:
        print("No media in the database. Seed some data first:")
        print("  uv run python -m seeder.faker_seeder")
        return

    print(f"Found {len(media_ids)} media items in DB.")
    print(f"Generating {row_count:,} review rows -> {output_path}")

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["user_id", "media_id", "rating", "comment"])
        writer.writeheader()
        for _ in range(row_count):
            writer.writerow({
                "user_id": random.randint(*USER_ID_RANGE),
                "media_id": random.choice(media_ids),
                "rating": round(random.uniform(RATING_MIN, RATING_MAX), 1),
                "comment": fake.sentence(nb_words=10),
            })

    size_kb = os.path.getsize(output_path) / 1024
    print(f"Done. File size: {size_kb:.1f} KB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate bulk review CSV")
    parser.add_argument("--rows", type=int, default=10_000, help="Number of rows (default 10000)")
    parser.add_argument("--out", default="bulk_reviews.csv", help="Output filename (default bulk_reviews.csv)")
    args = parser.parse_args()
    generate(args.rows, args.out)
