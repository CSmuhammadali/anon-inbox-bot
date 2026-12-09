#!/usr/bin/env bash
set -euo pipefail

# The schema is owned by Alembic: tables are never created implicitly.
echo "running database migrations..."
alembic upgrade head

exec "$@"
