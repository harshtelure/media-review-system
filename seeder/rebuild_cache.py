"""Rebuild the Redis top-rated sorted sets from the current DB. I run this after restoring
a backup or when Redis was cleared. We ping Redis first so we don't do a bunch of
DB work and then fail at the end. Run: uv run python -m seeder.rebuild_cache"""
import sys
from config.db import Session, init_db
from config.redis_client import redis_client, REDIS_HOST, REDIS_PORT
from cache.top_rated_cache import build_full_cache


def main():
    # Check Redis before doing DB work so we fail fast with a clear message.
    try:
        redis_client.ping()
    except Exception as e:
        print("Redis is not reachable.", file=sys.stderr)
        print(f"  Connection: {REDIS_HOST}:{REDIS_PORT}", file=sys.stderr)
        print(f"  Error: {e}", file=sys.stderr)
        print("", file=sys.stderr)
        print("Start Redis, then run this again:", file=sys.stderr)
        print("  Windows: install Redis or use Docker: docker run -p 6379:6379 redis", file=sys.stderr)
        print("  WSL/Linux: redis-server", file=sys.stderr)
        print("", file=sys.stderr)
        print("If Redis runs in WSL/Docker, from PowerShell you may need:", file=sys.stderr)
        print('  $env:REDIS_HOST="127.0.0.1"', file=sys.stderr)
        sys.exit(1)

    init_db()
    session = Session()
    try:
        build_full_cache(session)
        print("Redis top-rated cache rebuilt.")
    finally:
        session.close()


if __name__ == "__main__":
    main()
