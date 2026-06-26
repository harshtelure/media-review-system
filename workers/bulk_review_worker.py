"""Bulk load reviews from a CSV (e.g. from generate_csv.py). I split into batches and
process them in parallel with ThreadPoolExecutor, each batch with its own DB session
so we don't block on one big transaction. We only send notifications for rows we
actually inserted (skip invalid or duplicate user/media)."""
import csv
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from config.db import Session
from models.review import Review
from models.media import Media
from models.user import User
from models.validators import validate_rating, validate_positive_int, validate_comment
from observer.review_observer import notify_review_added

log = logging.getLogger(__name__)


def _validate_row(row: dict):
    user_id = validate_positive_int(row["user_id"], "user_id")
    media_id = validate_positive_int(row["media_id"], "media_id")
    rating = validate_rating(row["rating"])
    comment = validate_comment(row.get("comment") or "")
    return user_id, media_id, rating, comment


def _process_batch(batch: list[dict], batch_num: int, total_rows: int) -> tuple[int, dict[str, int]]:
    # One session per batch so we can commit and close without affecting other workers.
    session = Session()
    inserted_count = 0
    inserted_tuples: list[tuple[int, int, str]] = []
    skips: dict[str, int] = {"invalid_row": 0, "user_not_found": 0, "media_not_found": 0}
    try:
        for row in batch:
            try:
                user_id, media_id, rating, comment = _validate_row(row)
            except ValueError:
                skips["invalid_row"] += 1
                log.debug("Skipping invalid row in batch %d: %s", batch_num, row)
                continue

            # Skip rows that reference missing user or media instead of failing the whole batch.
            if session.query(User).filter(User.id == user_id).first() is None:
                skips["user_not_found"] += 1
                log.debug("Skipping row: user_id %d not found", user_id)
                continue
            if session.query(Media).filter(Media.id == media_id).first() is None:
                skips["media_not_found"] += 1
                log.debug("Skipping row: media_id %d not found", media_id)
                continue

            existing = (
                session.query(Review)
                .filter(Review.user_id == user_id, Review.media_id == media_id)
                .first()
            )
            if existing:
                existing.rating = rating
                existing.comment = comment
                review = existing
            else:
                review = Review(
                    user_id=user_id,
                    media_id=media_id,
                    rating=rating,
                    comment=comment,
                )
                session.add(review)
                inserted_tuples.append((user_id, media_id, comment, review))
                inserted_count += 1

        session.commit()

        # Notify observers only for rows we actually inserted (same as single-review flow).
        for user_id, media_id, comment, review in inserted_tuples:
            try:
                notify_review_added(user_id=user_id, media_id=media_id, comment=comment, created_at=review.created_at)
            except Exception:
                log.warning("Notify failed for user_id=%d media_id=%d", user_id, media_id, exc_info=True)

        skip_total = sum(skips.values())
        if skip_total:
            log.info(
                "Batch %d committed: %d inserted, %d skipped (user_id not found: %d, media_id not found: %d, invalid: %d)",
                batch_num, inserted_count, skip_total,
                skips["user_not_found"], skips["media_not_found"], skips["invalid_row"],
            )
        else:
            log.info("Batch %d committed (%d rows)", batch_num, inserted_count)
        return inserted_count, skips
    except Exception:
        session.rollback()
        log.exception("Batch %d failed", batch_num)
        raise
    finally:
        session.close()


def _chunk(lst: list, n: int) -> list[list]:
    return [lst[i : i + n] for i in range(0, len(lst), n)]


def _read_batches(filepath: str, batch_size: int, required: set):
    with open(filepath, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        header = set(reader.fieldnames or [])
        missing = required - header
        if missing:
            raise ValueError(f"CSV missing required columns: {', '.join(sorted(missing))}")
        batch = []
        batch_num = 0
        for row in reader:
            batch.append(row)
            if len(batch) >= batch_size:
                batch_num += 1
                yield batch_num, batch
                batch = []
        if batch:
            batch_num += 1
            yield batch_num, batch


def bulk_insert_from_csv(
    filepath: str, batch_size: int = 500, max_workers: int = 4
) -> tuple[int, list[Exception], dict[str, int]]:
    # CSV must have user_id, media_id, rating (comment optional).
    # Returns (total_inserted, list of batch errors, skip_counts).
    log.info("Bulk insert from %s (batch_size=%d, workers=%d)", filepath, batch_size, max_workers)

    required = {"user_id", "media_id", "rating"}
    errors: list[Exception] = []
    total_inserted = 0
    total_skips: dict[str, int] = {"invalid_row": 0, "user_not_found": 0, "media_not_found": 0}
    num_batches = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {}
        for batch_num, batch in _read_batches(filepath, batch_size, required):
            num_batches += 1
            future = executor.submit(_process_batch, batch, batch_num, 0)
            futures[future] = batch_num

        if num_batches == 0:
            raise ValueError("CSV file is empty or has no data rows")

        for future in as_completed(futures):
            batch_idx = futures[future]
            try:
                inserted, skips = future.result()
                total_inserted += inserted
                for k in total_skips:
                    total_skips[k] += skips.get(k, 0)
            except Exception as exc:
                log.error("Batch %d raised: %s", batch_idx, exc)
                errors.append(exc)

    if errors:
        log.error("%d batch(es) failed during bulk insert", len(errors))

    skip_total = sum(total_skips.values())
    if skip_total:
        log.info(
            "Bulk insert complete: %d inserted, %d skipped (user_id not found: %d, media_id not found: %d, invalid: %d) across %d batches",
            total_inserted, skip_total,
            total_skips["user_not_found"], total_skips["media_not_found"], total_skips["invalid_row"],
            num_batches,
        )
    else:
        log.info(
            "Bulk insert complete: %d reviews inserted across %d batches (%d workers)",
            total_inserted, num_batches, max_workers,
        )
    return (total_inserted, errors, total_skips)
