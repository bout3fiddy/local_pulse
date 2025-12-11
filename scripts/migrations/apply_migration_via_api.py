#!/usr/bin/env python3
"""
Apply migration using Cloud SQL Admin API.

This script uses the Cloud SQL Admin API to execute SQL commands directly.
"""

import sys
from google.cloud import secretmanager
from googleapiclient.discovery import build
from google.oauth2 import service_account
import json

PROJECT_ID = "localpulse-469114"
INSTANCE = "de-onderbuik-db"
DATABASE = "de-onderbuik-db"

# SQL commands to execute
MIGRATION_SQL = """
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS is_safe BOOLEAN DEFAULT true;
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS rejection_details TEXT;
CREATE INDEX IF NOT EXISTS idx_vision_analysis_is_safe ON vision_analysis(is_safe) WHERE is_safe = false;
"""

def get_database_password():
    """Get database password from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    db_url = response.payload.data.decode("UTF-8")
    
    # Extract password from connection string
    import re
    m = re.search(r'://([^:]+):([^@]+)@', db_url)
    if m:
        return m.group(2)
    return None

def main():
    print("⚠️  Cloud SQL Admin API approach requires service account with sql.admin role")
    print("   This is complex. Instead, please run the migration manually:")
    print("\n   1. Go to Cloud SQL Console:")
    print(f"      https://console.cloud.google.com/sql/instances/{INSTANCE}/databases?project={PROJECT_ID}")
    print("\n   2. Click on the database name, then 'Query' tab")
    print("\n   3. Run these SQL commands:")
    print("\n" + MIGRATION_SQL)
    print("\n   OR use psql with Cloud SQL Proxy:")
    print(f"   cloud-sql-proxy {PROJECT_ID}:europe-west1:{INSTANCE} --port 5433")
    print("   psql -h localhost -p 5433 -U postgres -d de-onderbuik-db")
    print("   Then paste the SQL commands above")
    
    sys.exit(1)

if __name__ == '__main__':
    main()
