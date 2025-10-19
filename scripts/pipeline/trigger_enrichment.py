#!/usr/bin/env python3
"""
Trigger Enrichment for Pending Posters

Purpose:
    Manually trigger enrichment worker to process pending posters.
    Useful for testing and manual processing.

Usage:
    python scripts/trigger_enrichment.py
    python scripts/trigger_enrichment.py --wait
"""

import argparse
import requests
import sys

ENRICHMENT_WORKER_URL = "https://enrichment-worker-940133235587.europe-west1.run.app"


def trigger_enrichment(wait_for_completion: bool = False) -> dict:
    """
    Trigger enrichment worker to process pending posters.
    
    @param wait_for_completion: Wait for enrichment to complete
    @return: Response from enrichment worker
    """
    print("🚀 Triggering enrichment worker...", file=sys.stderr)
    
    timeout = 120 if wait_for_completion else 10
    
    try:
        response = requests.post(
            f"{ENRICHMENT_WORKER_URL}/process",
            timeout=timeout
        )
        response.raise_for_status()
        
        result = response.json()
        
        print(f"✅ Enrichment triggered successfully", file=sys.stderr)
        print(f"   Processed: {result.get('processed', 0)}", file=sys.stderr)
        print(f"   Successful: {result['stats']['successful']}", file=sys.stderr)
        print(f"   Failed: {result['stats']['failed']}", file=sys.stderr)
        
        return result
        
    except requests.exceptions.Timeout:
        print(f"⚠️  Request timed out (enrichment may still be running)", file=sys.stderr)
        return {"status": "timeout"}
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Trigger enrichment worker to process pending posters"
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Wait for enrichment to complete (up to 120s)"
    )
    
    args = parser.parse_args()
    
    result = trigger_enrichment(wait_for_completion=args.wait)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    import json
    main()

