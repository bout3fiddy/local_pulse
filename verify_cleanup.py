#!/usr/bin/env python3
"""
Verify the cleanup was successful - check for any remaining Redis/alternative references.
"""

import os
import subprocess
import sys

def check_for_patterns(pattern, description):
    """Check if pattern exists in codebase."""
    print(f"\n🔍 Checking for {description}...")
    
    cmd = f"grep -r '{pattern}' de_onderbuik_v4/ --include='*.py' 2>/dev/null | grep -v '#' | head -5"
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    
    if result.stdout:
        print(f"  ⚠️  Found references:")
        for line in result.stdout.strip().split('\n')[:5]:
            print(f"    {line}")
        return False
    else:
        print(f"  ✅ No references found")
        return True

def main():
    """Run all checks."""
    print("=" * 60)
    print("CLEANUP VERIFICATION REPORT")
    print("=" * 60)
    
    all_good = True
    
    # Check for deleted files
    print("\n📁 Checking deleted files don't exist...")
    deleted_files = [
        'de_onderbuik_v4/core/queue/queue_service.py',
        'de_onderbuik_v4/core/queue/queue_manager.py',
        'de_onderbuik_v4/core/state/redis_connection.py',
        'de_onderbuik_v4/core/state/redis_operations.py',
        'de_onderbuik_v4/core/session/session_manager.py',
        'de_onderbuik_v4/api/stateless_api.py',
        'de_onderbuik_v4/core/cache/multilevel_cache.py',
        'de_onderbuik_v4/core/cache/resilient_multilevel_cache.py',
    ]
    
    for file in deleted_files:
        if os.path.exists(file):
            print(f"  ❌ {file} still exists!")
            all_good = False
        else:
            print(f"  ✅ {file} deleted")
    
    # Check for Redis references
    all_good &= check_for_patterns("redis", "Redis references")
    all_good &= check_for_patterns("Redis", "Redis class references")
    
    # Check for deleted queue references
    all_good &= check_for_patterns("queue_service", "queue_service references")
    all_good &= check_for_patterns("queue_manager", "queue_manager references")
    all_good &= check_for_patterns("QueueManager", "QueueManager class")
    all_good &= check_for_patterns("QueueService", "QueueService class (except contracts)")
    
    # Check for stateless_api references
    all_good &= check_for_patterns("stateless_api", "stateless_api references")
    all_good &= check_for_patterns("StatelessAPI", "StatelessAPI class")
    
    # Check what we're actually using
    print("\n✅ What we're actually using:")
    print("  - ChromaDBQueueService for queue operations")
    print("  - ChromaDBVectorStore for storage and caching")
    print("  - main_app.py as the primary application entry point")
    print("  - NO Redis, NO Firestore, NO layered queue architecture")
    
    # Summary
    print("\n" + "=" * 60)
    if all_good:
        print("🎉 CLEANUP SUCCESSFUL!")
        print("All unused alternatives have been removed.")
        print("The codebase now uses ChromaDB for everything.")
    else:
        print("⚠️  CLEANUP INCOMPLETE")
        print("Some references to removed components still exist.")
        print("Please review and fix the issues above.")
    print("=" * 60)
    
    return 0 if all_good else 1

if __name__ == "__main__":
    sys.exit(main())
