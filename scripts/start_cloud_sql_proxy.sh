#!/bin/bash
#
# Start Cloud SQL Proxy for local development
#
# This allows you to test cloud pipeline locally by connecting to Cloud SQL database
# through a secure authenticated proxy.
#
# Usage:
#   ./scripts/start_cloud_sql_proxy.sh
#
# The proxy will run in the foreground. Press Ctrl+C to stop.
# For background mode: ./scripts/start_cloud_sql_proxy.sh &
#

echo "🔌 Starting Cloud SQL Proxy..."
echo ""
echo "   Instance: localpulse-469114:europe-west1:de-onderbuik-db"
echo "   Port: 5433"
echo ""
echo "   To use in Python scripts:"
echo "   export USE_CLOUD_SQL_PROXY=true"
echo ""

# Unset service account credentials to use ADC (Application Default Credentials)
# which have the required cloudsql.client permissions
unset GOOGLE_APPLICATION_CREDENTIALS

cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433

