#!/usr/bin/env python3
"""
Trigger full re-enrichment: Stage 2 (Vision) followed by Stage 3 (Enrichment).

This script:
1. Triggers vision worker to process all pending posters (Stage 2)
2. Then triggers enrichment worker to process all vision-completed posters (Stage 3)
3. Repeats until all posters are processed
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


def trigger_service(url: str, token: str):
    """Trigger a Cloud Run service endpoint."""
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
        print(f"   ⚠️  Response: {result.stdout[:200]}")
        return None


def main():
    """Main entry point."""
    vision_url = "https://vision-worker-940133235587.europe-west1.run.app/process"
    enrichment_url = "https://enrichment-worker-940133235587.europe-west1.run.app/process"
    
    print("🚀 Starting Full Re-Enrichment Pipeline")
    print("=" * 80)
    print()
    
    token = get_auth_token()
    
    total_vision = 0
    total_enrichment = 0
    round_num = 0
    
    # Process in rounds until everything is done
    while True:
        round_num += 1
        print(f"\n{'='*80}")
        print(f"🔄 ROUND {round_num}")
        print(f"{'='*80}\n")
        
        # Step 1: Trigger Vision Worker (Stage 2)
        print("📷 Stage 2: Vision Analysis")
        print(f"   URL: {vision_url}")
        
        vision_result = trigger_service(vision_url, token)
        
        if not vision_result:
            print("   ❌ Failed to trigger vision worker")
            break
        
        vision_processed = vision_result.get('processed', 0)
        vision_stats = vision_result.get('stats', {})
        
        total_vision += vision_processed
        
        print(f"   ✅ Processed: {vision_processed} posters")
        print(f"      Successful: {vision_stats.get('successful', 0)}")
        print(f"      Failed: {vision_stats.get('failed', 0)}")
        
        if vision_processed == 0:
            print("   ℹ️  No more posters pending vision analysis")
        
        # Wait a bit for vision results to settle
        if vision_processed > 0:
            print("   ⏳ Waiting 5 seconds for database updates...")
            time.sleep(5)
        
        # Step 2: Trigger Enrichment Worker (Stage 3)
        print("\n🔍 Stage 3: Entity Enrichment")
        print(f"   URL: {enrichment_url}")
        
        enrichment_result = trigger_service(enrichment_url, token)
        
        if not enrichment_result:
            print("   ❌ Failed to trigger enrichment worker")
            break
        
        enrichment_processed = enrichment_result.get('processed', 0)
        enrichment_stats = enrichment_result.get('stats', {})
        
        total_enrichment += enrichment_processed
        
        print(f"   ✅ Processed: {enrichment_processed} posters")
        print(f"      Successful: {enrichment_stats.get('successful', 0)}")
        print(f"      Failed: {enrichment_stats.get('failed', 0)}")
        
        if enrichment_processed == 0:
            print("   ℹ️  No more posters pending enrichment")
        
        # If both are 0, we're done
        if vision_processed == 0 and enrichment_processed == 0:
            print("\n✅ All posters processed!")
            break
        
        # Wait before next round
        if vision_processed > 0 or enrichment_processed > 0:
            print("\n⏳ Waiting 10 seconds before next round...")
            time.sleep(10)
    
    print("\n" + "=" * 80)
    print("📊 RE-ENRICHMENT COMPLETE")
    print("=" * 80)
    print(f"Total Rounds: {round_num}")
    print(f"Total Vision Processed: {total_vision}")
    print(f"Total Enrichment Processed: {total_enrichment}")
    print()
    print("Next steps:")
    print("  1. Check database for standardized entity types")
    print("  2. Test frontend: http://localhost:8000")
    print("  3. Verify venues display correctly")
    print()


if __name__ == "__main__":
    main()

