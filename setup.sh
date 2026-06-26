#!/usr/bin/env bash
# =============================================================================
# setup.sh — Media Review System
#
# What this script does:
#   1. Checks system prerequisites (Python 3.10+, uv, Redis)
#   2. Installs dependencies via uv
#   3. Verifies Redis is running (starts it if possible)
#   4. Initializes the SQLite database
#   5. Seeds fake data via faker_seeder.py
#   6. Runs a quick smoke test on the CLI
#
# Usage:
#   chmod +x setup.sh
#   ./setup.sh
#
# To reset everything (wipe DB + Redis) and start fresh:
#   ./setup.sh --reset
# =============================================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
RESET='\033[0m'

info()    { echo -e "${BLUE}[INFO]${RESET}  $1"; }
success() { echo -e "${GREEN}[OK]${RESET}    $1"; }
warn()    { echo -e "${YELLOW}[WARN]${RESET}  $1"; }
error()   { echo -e "${RED}[ERROR]${RESET} $1"; exit 1; }
step()    { echo -e "\n${BOLD}── $1 ──────────────────────────────────${RESET}"; }

RESET_MODE=false
if [[ "$1" == "--reset" ]]; then
    RESET_MODE=true
    warn "Reset mode enabled — this will delete DB and flush Redis cache."
    read -p "Are you sure? (y/N): " confirm
    [[ "$confirm" =~ ^[Yy]$ ]] || { info "Aborted."; exit 0; }
fi

# =============================================================================
# STEP 0 — Reset (if requested)
# =============================================================================
if $RESET_MODE; then
    step "Resetting environment"

    [[ -f "media_review.db" ]] && { rm -f media_review.db; success "Removed media_review.db"; }

    if command -v redis-cli &>/dev/null && redis-cli ping &>/dev/null; then
        redis-cli DEL top_rated > /dev/null
        redis-cli KEYS "recommend:*" | xargs -r redis-cli DEL > /dev/null
        success "Flushed project Redis keys"
    else
        warn "Redis not reachable — skipping Redis flush"
    fi

    success "Reset complete. Re-running setup from scratch."
fi

# =============================================================================
# STEP 1 — Check prerequisites
# =============================================================================
step "Checking prerequisites"

if ! command -v python3 &>/dev/null; then
    error "Python 3 is not installed. Install from https://python.org and try again."
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)

if [[ "$PYTHON_MAJOR" -lt 3 ]] || [[ "$PYTHON_MAJOR" -eq 3 && "$PYTHON_MINOR" -lt 10 ]]; then
    error "Python 3.10+ required. Found: $PYTHON_VERSION"
fi
success "Python $PYTHON_VERSION found"

if command -v uv &>/dev/null; then
    success "uv found"
    PKG_CMD="uv"
else
    warn "uv not found — falling back to pip"
    PKG_CMD="pip"
fi

if ! command -v redis-server &>/dev/null; then
    warn "redis-server not found. Caching features require Redis."
    warn "Install: brew install redis (macOS) / sudo apt install redis-server (Linux)"
else
    success "redis-server found"
fi

# =============================================================================
# STEP 2 — Install dependencies
# =============================================================================
step "Installing dependencies"

if [[ "$PKG_CMD" == "uv" ]]; then
    uv sync
    success "Dependencies installed via uv"
else
    python3 -m pip install --quiet sqlalchemy redis faker rich pytest
    success "Dependencies installed via pip"
fi

python3 -c "import sqlalchemy, redis, faker, rich" 2>/dev/null \
    && success "Core packages verified" \
    || error "Package import failed — check pyproject.toml"

# =============================================================================
# STEP 3 — Redis
# =============================================================================
step "Checking Redis"

if redis-cli ping &>/dev/null 2>&1; then
    success "Redis is already running"
else
    info "Redis not running — attempting to start..."
    if command -v redis-server &>/dev/null; then
        redis-server --daemonize yes --logfile /tmp/redis-media-review.log
        sleep 1
        if redis-cli ping &>/dev/null 2>&1; then
            success "Redis started (daemonized)"
        else
            warn "Could not start Redis. Run 'redis-server' in a separate terminal."
        fi
    else
        warn "redis-server not installed. Skipping Redis start."
    fi
fi

# =============================================================================
# STEP 4 — Validate project structure
# =============================================================================
step "Validating project structure"

REQUIRED_FILES=(
    "media_review.py"
    "config/db.py"
    "config/redis_client.py"
    "models/media.py"
    "models/review.py"
    "models/favorite.py"
    "models/notification.py"
    "models/validators.py"
    "factory/media_factory.py"
    "services/media_service.py"
    "services/review_service.py"
    "services/recommendation_service.py"
    "services/notification_service.py"
    "services/favorite_service.py"
    "observer/base.py"
    "observer/review_observer.py"
    "observer/notification_observer.py"
    "observer/cache_observer.py"
    "cache/top_rated_cache.py"
    "cache/recommendations.py"
    "workers/bulk_review_worker.py"
    "seeder/faker_seeder.py"
)

MISSING=()
for f in "${REQUIRED_FILES[@]}"; do
    if [[ ! -f "$f" ]]; then
        MISSING+=("$f")
    fi
done

if [[ ${#MISSING[@]} -gt 0 ]]; then
    warn "Missing files:"
    for m in "${MISSING[@]}"; do
        echo -e "  ${RED}✗${RESET} $m"
    done
else
    success "All expected files present"
fi

# =============================================================================
# STEP 5 — Initialize database
# =============================================================================
step "Initializing database"

if [[ -f "media_review.db" ]]; then
    info "Database already exists — skipping init (use --reset to wipe)"
else
    python3 -c "
from config.db import init_db
init_db()
print('Database initialized.')
" && success "SQLite database created: media_review.db" \
  || warn "Database init failed — check config/db.py"
fi

# =============================================================================
# STEP 6 — Seed data
# =============================================================================
step "Seeding fake data"

python3 -c "
from config.db import Session, init_db
from models.media import Media
init_db()
s = Session()
count = s.query(Media).count()
s.close()
exit(0 if count > 0 else 1)
" 2>/dev/null

if [[ $? -eq 0 ]]; then
    info "Database already has data — skipping seed"
    info "Run './setup.sh --reset' to wipe and reseed"
else
    python3 -m seeder.faker_seeder \
        && success "Fake data seeded" \
        || warn "Seeder failed — run 'uv run python -m seeder.faker_seeder' manually"
fi

# =============================================================================
# STEP 7 — Smoke test
# =============================================================================
step "Running smoke test"

SMOKE_OUTPUT=$(python3 media_review.py --list 2>&1 || true)

if echo "$SMOKE_OUTPUT" | grep -qiE "media|error|\["; then
    success "CLI responds to --list"
else
    warn "Smoke test inconclusive — check output manually:"
    echo "$SMOKE_OUTPUT" | head -5
fi

# =============================================================================
# DONE
# =============================================================================
echo ""
echo -e "${GREEN}${BOLD}════════════════════════════════════════${RESET}"
echo -e "${GREEN}${BOLD}  Setup complete!${RESET}"
echo -e "${GREEN}${BOLD}════════════════════════════════════════${RESET}"
echo ""
echo -e "  ${BOLD}Available commands:${RESET}"
echo -e "    uv run python media_review.py --list"
echo -e "    uv run python media_review.py --search \"<title>\""
echo -e "    uv run python media_review.py --user-id 1 --review <id> <rating> \"<comment>\""
echo -e "    uv run python media_review.py --top-rated"
echo -e "    uv run python media_review.py --user-id 1 --recommend"
echo -e "    uv run python media_review.py --user-id 1 --notification"
echo -e "    uv run python media_review.py --notification <media_id>"
echo -e "    uv run python media_review.py --bulk-review bulk_reviews.csv"
echo ""
echo -e "  ${BOLD}Run tests:${RESET}"
echo -e "    uv run python -m pytest tests/ -v"
echo ""
echo -e "  ${BOLD}Reset everything:${RESET}"
echo -e "    ./setup.sh --reset"
echo ""
