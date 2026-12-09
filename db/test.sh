#!/usr/bin/env bash
# Local check: migrate an empty database twice, then run the smoke test.
# Usage: TEST_DATABASE_URL=postgresql://user:pass@localhost/empty_db db/test.sh
# Never point this at production: it drops and recreates the public schema.
set -euo pipefail

: "${TEST_DATABASE_URL:?TEST_DATABASE_URL is not set}"
case "$TEST_DATABASE_URL" in
    *supabase*) echo "refusing to run against a Supabase database" >&2; exit 1 ;;
esac
here="$(cd "$(dirname "$0")" && pwd)"

psql "$TEST_DATABASE_URL" -v ON_ERROR_STOP=1 -q -X -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
DATABASE_URL="$TEST_DATABASE_URL" "$here/migrate.sh"
DATABASE_URL="$TEST_DATABASE_URL" "$here/migrate.sh"      # second run must apply nothing
psql "$TEST_DATABASE_URL" -q -X -f "$here/tests/smoke.sql"
