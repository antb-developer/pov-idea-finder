#!/usr/bin/env bash
# Apply pending migrations in db/migrations/ in filename order. Safe to rerun.
# Usage: DATABASE_URL=postgresql://... db/migrate.sh
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL is not set}"
dir="$(cd "$(dirname "$0")" && pwd)/migrations"
psql_q() { psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -X "$@"; }

psql_q -c "CREATE TABLE IF NOT EXISTS schema_migrations (
             filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now());
           ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY;"

applied=0
for file in "$dir"/*.sql; do
    name="$(basename "$file")"
    if [ "$(psql_q -At -v name="$name" <<<"SELECT 1 FROM schema_migrations WHERE filename = :'name'")" = "1" ]; then
        continue
    fi
    echo "applying $name"
    # One transaction per migration: it applies fully or not at all.
    psql_q -1 -v name="$name" -f "$file" -f - <<<"INSERT INTO schema_migrations (filename) VALUES (:'name');"
    applied=$((applied + 1))
done
echo "done: $applied applied"
