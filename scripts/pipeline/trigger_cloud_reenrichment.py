#!/usr/bin/env python3
"""
Trigger Cloud Run enrichment worker to process all pending posters.

This script repeatedly calls the /process endpoint until all posters are processed.
"""

import subprocess
import time
import json


def get_auth_token():
    """Get gcloud identity token for Cloud Run authentication."""
    result = subprocess.run(
        ['gcloud', 'auth', 'print-identity-token'],
        capture_output=True,
        text=True
    )
    return result.stdout.strip()


def trigger_enrichment_batch(url: str, token: str):
    """Trigger one enrichment batch."""
    result = subprocess.run(
        [
            'curl', '-s', '-X', 'POST', url,
            '-H', f'Authorization: Bearer {token}',
            '-H', 'Content-Type: application/json',
            '-d', '{}'
        ],
        capture_output=True,
        text=True
    )
    
    try:
        return json.loads(result.stdout)
    except:
        print(f"   ⚠️  Response: {result.stdout[:100]}")
        return None


def main():
    """Main entry point."""
    enrichment_url = "https://enrichment-worker-940133235587.europe-west1.run.app/process"
    
    print("🚀 Triggering Cloud Run enrichment worker...")
    print(f"   URL: {enrichment_url}")
    print()
    
    token = get_auth_token()
    
    total_processed = 0
    total_successful = 0
    total_failed = 0
    batch_num = 0
    
    # Single batch requested by user
    batch_num += 1
    print(f"🔄 Batch {batch_num} (full run):")

    result = trigger_enrichment_batch(enrichment_url, token)

    if not result:
        print("   ❌ Failed to trigger batch")
    else:
        processed = result.get('processed', 0)
        stats = result.get('stats', {})
        successful = stats.get('successful', 0)
        failed = stats.get('failed', 0)

        total_processed += processed
        total_successful += successful
        total_failed += failed

        print(f"   Processed: {processed} posters")
        print(f"   Successful: {successful}")
        print(f"   Failed: {failed}")
        print()

        if processed == 0:
            print("✅ All posters processed!")
        else:
            print("⚠️  Some posters remaining. Rerun this script if needed.")
    
    print("=" * 80)
    print(f"📊 Re-Enrichment Summary:")
    print(f"   Total Processed: {total_processed}")
    print(f"   Successful: {total_successful}")
    print(f"   Failed: {total_failed}")
    print(f"   Batches: {batch_num}")
    print()
    print("Next step: Verify re-enrichment results")
    print(f"  python scripts/db/query_gcp_db.py")


if __name__ == "__main__":
    main()

