#!/usr/bin/env sh
set -e

echo "[*] Initializing JanSeva Microfinance Backend..."

# Wait for database if DATABASE_URL is set
if [ -n "$DATABASE_URL" ]; then
    echo "[*] Verifying database connectivity..."
    python - <<'EOF'
import os, sys, time
from sqlalchemy import create_engine, text

db_url = os.getenv("DATABASE_URL")
if not db_url:
    sys.exit(0)

# Connect retry loop (up to 30s)
for attempt in range(1, 31):
    try:
        engine = create_engine(db_url, pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"[+] Successfully connected to database (attempt {attempt}).")
        sys.exit(0)
    except Exception as e:
        print(f"    [attempt {attempt}/30] Database not ready yet ({e}). Waiting 1s...")
        time.sleep(1)

print("[!] Database connection timed out after 30 attempts.", file=sys.stderr)
sys.exit(1)
EOF
fi

# Run database schema migrations
echo "[*] Applying database migrations (alembic upgrade head)..."
alembic upgrade head
echo "[+] Migrations applied successfully."

# Start uvicorn server
echo "[*] Launching Uvicorn ASGI server on port 8000..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-2}
