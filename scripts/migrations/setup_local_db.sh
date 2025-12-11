#!/bin/bash
# Setup Local Database for Stage 1 Testing
#
# Creates local Postgres database and runs migrations.
# Requires: postgresql installed and running locally

set -e

DB_NAME="${DB_NAME:-localpulse}"
DB_USER="${DB_USER:-postgres}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"

echo "🔧 Setting up local database: $DB_NAME"

# Create database if it doesn't exist
createdb -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" "$DB_NAME" 2>/dev/null || echo "ℹ️  Database already exists"

# Run migrations
echo "📦 Running migrations..."

# Full schema reset
if [ -f "migrations/RESET_FULL.sql" ]; then
    echo "  - Running RESET_FULL.sql..."
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -f migrations/RESET_FULL.sql > /dev/null
fi

# Stage 1 schema migration
if [ -f "migrations/008_stage1_schema.sql" ]; then
    echo "  - Running 008_stage1_schema.sql..."
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -f migrations/008_stage1_schema.sql > /dev/null
fi

echo "✅ Local database ready!"
echo ""
echo "Connection string:"
echo "  DATABASE_URL=postgresql://$DB_USER@$DB_HOST:$DB_PORT/$DB_NAME"
