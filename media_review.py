"""Main CLI for the media review system. There’s no login—we use --user-id for any
command that needs a user (reviews, favorites, recommendations, notifications). I
kept the entry point in one file and delegated real work to services so the CLI stays
mostly parsing args and formatting output with Rich."""
import argparse
import logging
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from config.db import Session, init_db
from services import (
    media_service,
    review_service,
    recommendation_service,
    notification_service,
    favorite_service,
    user_service,
)
from workers.bulk_review_worker import bulk_insert_from_csv
from cache.top_rated_cache import get_top_rated
from models.enums import MediaType

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
from config.logging_config import setup_logging
setup_logging()
log = logging.getLogger(__name__)
console = Console()

# Colors per media type so the list view is easier to scan.
_TYPE_COLORS = {
    MediaType.SONG: "cyan",
    MediaType.MOVIE: "magenta",
    MediaType.SHOW: "green",
}


def _require_user_id(args) -> int:
    # Several commands need a user; fail with a clear message instead of a traceback.
    if args.user_id is None:
        console.print(Panel("[red]This command requires --user-id (e.g. --user-id 1).[/red]", title="Error"))
        sys.exit(1)
    return args.user_id


def _styled_type(media_type) -> str:
    if isinstance(media_type, MediaType):
        color = _TYPE_COLORS.get(media_type, "white")
        return f"[{color}]{media_type.value}[/{color}]"
    return str(media_type) if media_type else ""


def _creator_count_headers(media_type: str | None):
    """Return (creator_header, count_header) for table. None = mixed list (generic labels)."""
    if media_type == "song":
        return "Artist", "Times listened"
    if media_type == "movie":
        return "Director", "Duration (min)"
    if media_type == "show":
        return "Creator", "Episodes"
    return "Creator", "Count"


def _media_table(rows, title: str, media_type: str | None = None) -> Table:
    # Shared table layout for --list, --search. When media_type is set, use type-specific column headers.
    count = len(rows)
    t = Table(
        title=f"{title}  ({count} item{'s' if count != 1 else ''})",
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        show_lines=True,
    )
    creator_header, count_header = _creator_count_headers(media_type)
    show_type_col = media_type is None  # Hide "Media type" when listing a single type
    t.add_column("#", style="dim", justify="right", width=5)
    t.add_column("ID", style="dim", justify="right", width=5)
    t.add_column("Title", style="bold", min_width=20)
    t.add_column("Release year", justify="right", width=10)
    t.add_column(creator_header, width=14)
    t.add_column(count_header, justify="right", width=14)
    t.add_column("Genre", width=12)
    if show_type_col:
        t.add_column("Media type", justify="center", width=10)
    for idx, m in enumerate(rows, 1):
        yr = getattr(m, "release_year", None) or ""
        creator = getattr(m, "creator", None) or "-"
        count_val = getattr(m, "count", None)
        count_str = str(count_val) if count_val is not None else "-"
        row = [
            str(idx),
            str(m.id),
            m.title,
            str(yr),
            creator,
            count_str,
            m.genre or "",
        ]
        if show_type_col:
            row.append(_styled_type(getattr(m, "type", "")))
        t.add_row(*row)
    return t


def _media_detail_panel(m) -> Table:
    # One media: show media-type-specific metadata labels (Artist/Director/Creator, Times listened/Duration/Episodes).
    t = Table(
        title=f"Media #{m.id}",
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        show_lines=True,
    )
    t.add_column("Field", style="dim", width=18)
    t.add_column("Value", min_width=20)
    t.add_row("ID", str(m.id))
    t.add_row("Title", m.title)
    t.add_row("Media type", _styled_type(getattr(m, "type", None)))
    t.add_row("Release year", str(getattr(m, "release_year", None) or ""))
    t.add_row("Genre", m.genre or "")
    mt = getattr(m, "type", None)
    creator_val = getattr(m, "creator", None) or "-"
    count_val = getattr(m, "count", None)
    if mt == MediaType.SONG:
        t.add_row("Artist", creator_val)
        t.add_row("Times listened", str(count_val if count_val is not None else 0))
    elif mt == MediaType.MOVIE:
        t.add_row("Director", creator_val)
        t.add_row("Duration (min)", str(count_val) if count_val is not None else "-")
    elif mt == MediaType.SHOW:
        t.add_row("Creator", creator_val)
        t.add_row("Episodes", str(count_val) if count_val is not None else "-")
    else:
        t.add_row("Creator", creator_val)
        t.add_row("Count", str(count_val) if count_val is not None else "-")
    return t


def _success(msg: str):
    console.print(Panel(f"[green]{msg}[/green]", title="Success", border_style="green"))


def _error(msg: str):
    console.print(Panel(f"[red]{msg}[/red]", title="Error", border_style="red"))


def _info(msg: str):
    console.print(Panel(f"[yellow]{msg}[/yellow]", title="Info", border_style="yellow"))


def _parse_year(raw: str) -> int | None:
    # CLI passes "0" for unknown year; we store None so it's clear we don't know.
    if not raw or raw == "0":
        return None
    return int(raw)


def main():
    parser = argparse.ArgumentParser(
        description="Media Review System (no login; use --user-id for user-scoped commands)",
    )
    parser.add_argument("--user-id", type=int, metavar="ID",
                        help="User ID for review/recommend/favorite/notification")
    parser.add_argument("--init-db", action="store_true",
                        help="Create/update DB schema (run once at setup or when schema changes)")

    # I grouped flags so --help is readable: query vs create.
    group = parser.add_argument_group("query commands")
    group.add_argument("--list", action="store_true", help="List all media")
    group.add_argument("--search", metavar="TITLE", help="Search media by title")
    group.add_argument("--type", dest="media_type", choices=MediaType.values(), metavar="TYPE",
                       help="Filter by type: song, movie, show (use with --list or --search)")
    group.add_argument("--top-rated", action="store_true", help="Show top rated media")
    group.add_argument("--recommend", action="store_true", help="Get recommendations (needs --user-id)")
    group.add_argument("--notification", nargs="?", const="user", metavar="MEDIA_ID",
                       help="Show notifications (--notification = user list from Redis, then flush; --notification MEDIA_ID = media list from Redis, then flush)")
    group.add_argument("--media", type=int, metavar="MEDIA_ID", help="Show single media by ID (media-specific details, no type column)")

    create = parser.add_argument_group("create commands")
    create.add_argument("--add-user", metavar="USERNAME", help="Create a new user (username)")
    create.add_argument("--add-song", nargs=4, metavar=("TITLE", "GENRE", "ARTIST", "YEAR"),
                        help="Add a song (YEAR=0 for unknown)")
    create.add_argument("--add-movie", nargs=5, metavar=("TITLE", "GENRE", "DIRECTOR", "DURATION", "YEAR"),
                        help="Add a movie (DURATION in minutes, YEAR=0 for unknown)")
    create.add_argument("--add-show", nargs=5, metavar=("TITLE", "GENRE", "CREATOR", "EPISODES", "YEAR"),
                        help="Add a show (YEAR=0 for unknown)")
    create.add_argument("--review", nargs=3, metavar=("MEDIA_ID", "RATING", "COMMENT"),
                        help="Add a review (rating 0-10, needs --user-id)")
    create.add_argument("--bulk-review", metavar="CSV_FILE",
                        help="Bulk insert reviews from CSV (columns: user_id,media_id,rating,comment)")
    create.add_argument("--add-favorite", type=int, metavar="MEDIA_ID",
                        help="Add media to favorites (needs --user-id)")

    args = parser.parse_args()
    if args.init_db:
        init_db()
    session = Session()

    try:
        if args.add_user is not None:
            try:
                user = user_service.add_user(session, args.add_user)
                _success(f"User created: id={user.id}, username={user.username!r}")
            except ValueError as e:
                _error(str(e))
                sys.exit(1)

        elif args.list:
            results = media_service.get_all(session, media_type=args.media_type)
            title = "All Media"
            if args.media_type:
                title = f"All {args.media_type.capitalize()}s"
            console.print()
            console.print(_media_table(results, title, media_type=args.media_type))
            console.print()

        elif args.search is not None:
            try:
                results = media_service.search(
                    session, title_term=args.search, media_type=args.media_type,
                )
            except ValueError as e:
                _error(str(e))
                sys.exit(1)
            label = f"Search: '{args.search}'"
            if args.media_type:
                label += f" (type={args.media_type})"
            console.print()
            console.print(_media_table(results, label, media_type=args.media_type))
            console.print()

        elif args.media is not None:
            m = media_service.get_by_id(session, args.media)
            if m is None:
                _error(f"Media id {args.media} not found.")
                sys.exit(1)
            console.print()
            console.print(_media_detail_panel(m))
            console.print()

        elif args.add_song:
            title, genre, artist, year_s = args.add_song
            try:
                m = media_service.create_media(
                    session, "song", title=title, genre=genre,
                    artist=artist, release_year=_parse_year(year_s),
                )
                _success(f"Song added  (id={m.id}, title={m.title!r})")
            except ValueError as e:
                _error(str(e))
                sys.exit(1)

        elif args.add_movie:
            title, genre, director, duration_s, year_s = args.add_movie
            try:
                try:
                    duration = int(duration_s)
                except ValueError:
                    raise ValueError(f"Duration must be a whole number (minutes), got {duration_s!r}")
                m = media_service.create_media(
                    session, "movie", title=title, genre=genre,
                    director=director, duration=duration,
                    release_year=_parse_year(year_s),
                )
                _success(f"Movie added  (id={m.id}, title={m.title!r})")
            except ValueError as e:
                _error(str(e))
                sys.exit(1)

        elif args.add_show:
            title, genre, creator, episodes_s, year_s = args.add_show
            try:
                try:
                    episodes = int(episodes_s)
                except ValueError:
                    raise ValueError(f"Episodes must be a whole number, got {episodes_s!r}")
                m = media_service.create_media(
                    session, "show", title=title, genre=genre,
                    creator=creator, episodes=episodes,
                    release_year=_parse_year(year_s),
                )
                _success(f"Show added  (id={m.id}, title={m.title!r})")
            except ValueError as e:
                _error(str(e))
                sys.exit(1)

        elif args.review:
            user_id = _require_user_id(args)
            try:
                user_service.ensure_user_exists(session, user_id)
            except ValueError as e:
                    _error(str(e))
                    sys.exit(1)
            media_id_s, rating_s, comment = args.review
            try:
                review_service.add_review(
                    session,
                    user_id=user_id,
                    media_id=int(media_id_s),
                    rating=float(rating_s),
                    comment=comment or "",
                )
                _success("Review added successfully!")
            except ValueError as e:
                _error(str(e))
                sys.exit(1)

        elif args.bulk_review:
            try:
                total_inserted, errors, skips = bulk_insert_from_csv(args.bulk_review)
                if errors:
                    _error(f"Bulk insert finished with {len(errors)} batch failure(s). Total inserted: {total_inserted}. Check logs.")
                    sys.exit(1)
                skip_total = sum(skips.values())
                if skip_total:
                    _success(
                        f"Bulk insert complete: {total_inserted} inserted, {skip_total} skipped "
                        f"(user_id not found: {skips['user_not_found']}, media_id not found: {skips['media_not_found']}, invalid: {skips['invalid_row']})."
                    )
                else:
                    _success(f"Bulk insert complete. {total_inserted} reviews inserted.")
            except (ValueError, FileNotFoundError) as e:
                _error(str(e))
                sys.exit(1)

        elif args.add_favorite is not None:
            user_id = _require_user_id(args)
            try:
                user_service.ensure_user_exists(session, user_id)
            except ValueError as e:
                _error(str(e))
                sys.exit(1)
            try:
                favorite_service.add_favorite(session, user_id=user_id, media_id=args.add_favorite)
                _success(f"Media {args.add_favorite} added to favorites for user {user_id}.")
            except ValueError as e:
                _error(str(e))
                sys.exit(1)

        elif args.top_rated:
            results = get_top_rated(10, session=session, media_type=args.media_type)
            if not results:
                _info("No top-rated data (no reviews in the last 5 years).")
            else:
                title = "Top Rated Media"
                if args.media_type:
                    title = f"Top Rated {args.media_type.capitalize()}s"
                creator_header, count_header = _creator_count_headers(args.media_type)
                show_type_col = args.media_type is None
                table = Table(
                    title=title,
                    show_header=True,
                    header_style="bold cyan",
                    border_style="dim",
                    show_lines=True,
                )
                table.add_column("#", style="dim", justify="right", width=5)
                table.add_column("ID", style="dim", justify="right", width=5)
                table.add_column("Title", style="bold", min_width=20)
                table.add_column("Release year", justify="right", width=10)
                table.add_column(creator_header, width=14)
                table.add_column(count_header, justify="right", width=14)
                table.add_column("Genre", width=12)
                if show_type_col:
                    table.add_column("Media type", justify="center", width=10)
                table.add_column("Score", justify="right", style="green", width=8)
                for idx, row in enumerate(results, 1):
                    mid, title_val, yr, creator, count_val, genre, mtype, score = (row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7])
                    count_str = str(count_val) if count_val is not None else "-"
                    r = [str(idx), str(mid), str(title_val or ""), str(yr or ""), str(creator or "-"), count_str, str(genre or "")]
                    if show_type_col:
                        r.append(_styled_type(mtype))
                    r.append(f"{score:.2f}")
                    table.add_row(*r)
                console.print()
                console.print(table)
                console.print()

        elif args.recommend:
            user_id = _require_user_id(args)
            try:
                user_service.ensure_user_exists(session, user_id)
            except ValueError as e:
                _error(str(e))
                sys.exit(1)
            results = recommendation_service.get_recommendations(session, user_id, media_type=args.media_type)
            if not results:
                _info("No recommendations found for this user.")
            else:
                title = f"Recommendations for User {user_id}"
                if args.media_type:
                    title = f"Recommendations for User {user_id} ({args.media_type})"
                creator_header, count_header = _creator_count_headers(args.media_type)
                show_type_col = args.media_type is None
                table = Table(
                    title=title,
                    show_header=True,
                    header_style="bold cyan",
                    border_style="dim",
                    show_lines=True,
                )
                table.add_column("#", style="dim", justify="right", width=5)
                table.add_column("ID", style="dim", justify="right", width=5)
                table.add_column("Title", style="bold", min_width=20)
                table.add_column("Release year", justify="right", width=10)
                table.add_column(creator_header, width=14)
                table.add_column(count_header, justify="right", width=14)
                table.add_column("Genre", width=12)
                if show_type_col:
                    table.add_column("Media type", justify="center", width=10)
                for idx, item in enumerate(results, 1):
                    count_val = item.get("count")
                    count_str = str(count_val) if count_val is not None else "-"
                    r = [
                        str(idx), str(item["id"]), item["title"], str(item.get("release_year") or ""),
                        str(item.get("creator") or "-"), count_str, item.get("genre", ""),
                    ]
                    if show_type_col:
                        mt_str = item.get("type", "")
                        try:
                            mt_str = _styled_type(MediaType(mt_str))
                        except ValueError:
                            pass
                        r.append(mt_str)
                    table.add_row(*r)
                console.print()
                console.print(table)
                console.print()

        elif args.notification is not None:
            try:
                if args.notification == "user":
                    user_id = _require_user_id(args)
                    try:
                        user_service.ensure_user_exists(session, user_id)
                    except ValueError as e:
                        _error(str(e))
                        sys.exit(1)
                    notes = notification_service.get_user_notifications(session, user_id)
                    notification_service.flush_user_notifications(user_id)
                    label = f"Notifications for User {user_id} (reviews on your favorites)"
                else:
                    media_id = int(args.notification)
                    notes = notification_service.get_media_notifications_from_redis(media_id)
                    label = f"Notifications for Media #{args.notification}"
                    if notes:
                        notification_service.flush_media_notifications(media_id)
                if not notes:
                    _info("No notifications.")
                else:
                    # User path: Media, Message, Date/Time. Media path: User ID, Review, Date/Time.
                    is_user_list = args.notification == "user"
                    table = Table(
                        title=f"{label}  ({len(notes)} item{'s' if len(notes) != 1 else ''}) — newest first",
                        show_header=True,
                        header_style="bold cyan",
                        border_style="dim",
                        show_lines=True,
                    )
                    table.add_column("#", style="dim", justify="right", width=5)
                    if is_user_list:
                        table.add_column("Media", justify="right", width=8)
                        table.add_column("Message", min_width=40)
                    else:
                        table.add_column("User ID", justify="right", width=10)
                        table.add_column("Review", min_width=40)
                    table.add_column("Date / Time", style="dim", width=22)
                    for idx, note in enumerate(notes, 1):
                        dt_str = note.created_at.strftime("%Y-%m-%d %H:%M:%S") if getattr(note, "created_at", None) else (getattr(note, "timestamp", "") or "")
                        if is_user_list:
                            table.add_row(str(idx), str(note.media_id), note.message, dt_str)
                        else:
                            table.add_row(str(idx), str(note.user_id), note.review, dt_str)
                    console.print()
                    console.print(table)
                    console.print()
            except SystemExit:
                raise
            except Exception as e:
                _error(f"Notifications unavailable: {e}")
                sys.exit(1)

        else:
            parser.print_help()
    finally:
        session.close()  # Always release the connection, even on error or early exit.


if __name__ == "__main__":
    main()
