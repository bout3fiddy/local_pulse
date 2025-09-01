#!/usr/bin/env python3
"""
Cache analytics and statistics script for De Onderbuik v3.

This script provides detailed cache analytics, performance monitoring,
and optimization recommendations for administrators.

Usage:
    poetry run python scripts/cache_stats.py --help
    poetry run python scripts/cache_stats.py --overview
    poetry run python scripts/cache_stats.py --performance --hours 24
    poetry run python scripts/cache_stats.py --recommendations

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import argparse
import sys
import json
from pathlib import Path
from datetime import datetime, timedelta

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from de_onderbuik_v3.storage.cache import (
    CacheMonitor,
    CacheTierManager,
    CacheInvalidator
)
from de_onderbuik_v3.core.config.settings import get_settings

import structlog

logger = structlog.get_logger(__name__)


def format_bytes(bytes_value):
    """Format bytes value to human readable format."""
    if bytes_value is None:
        return "N/A"
    
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_value < 1024.0:
            return f"{bytes_value:.2f} {unit}"
        bytes_value /= 1024.0
    return f"{bytes_value:.2f} TB"


def format_percentage(value):
    """Format percentage value."""
    if value is None:
        return "N/A"
    return f"{value:.1%}"


def format_duration(seconds):
    """Format duration in seconds to human readable format."""
    if seconds is None:
        return "N/A"
    
    if seconds < 1:
        return f"{seconds*1000:.1f}ms"
    elif seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        return f"{seconds/60:.1f}m"
    else:
        return f"{seconds/3600:.1f}h"


async def show_cache_overview():
    """Show comprehensive cache overview."""
    print("📊 Cache System Overview\n")
    
    try:
        monitor = CacheMonitor()
        
        # Collect current metrics
        print("🔄 Collecting cache metrics...")
        metrics = await monitor.collect_metrics(window_count=1, include_namespaces=True)
        
        if "error" in metrics:
            print(f"❌ Failed to collect metrics: {metrics['error']}")
            return
        
        # Overview statistics
        print("=" * 60)
        print("CACHE SYSTEM OVERVIEW")
        print("=" * 60)
        
        insights = metrics.get("insights", {})
        print(f"Overall Health: {insights.get('overall_health', 'unknown').upper()}")
        print(f"Total Requests: {insights.get('total_requests', 0):,}")
        print(f"Overall Hit Rate: {format_percentage(insights.get('overall_hit_rate'))}")
        print(f"Collection Time: {metrics.get('collection_timestamp', 'unknown')}")
        
        # Tier-by-tier breakdown
        print("\n" + "=" * 60)
        print("CACHE TIER PERFORMANCE")
        print("=" * 60)
        
        tier_metrics = metrics.get("metrics", {})
        
        for tier, data in tier_metrics.items():
            print(f"\n{tier} Cache:")
            print(f"  Hits: {data.get('hits', 0):,}")
            print(f"  Misses: {data.get('misses', 0):,}")
            print(f"  Total Requests: {data.get('total_requests', 0):,}")
            print(f"  Hit Rate: {format_percentage(data.get('hit_rate'))}")
            print(f"  Miss Rate: {format_percentage(data.get('miss_rate'))}")
            print(f"  Avg Hit Latency: {format_duration(data.get('avg_hit_latency_ms', 0) / 1000)}")
            print(f"  Avg Miss Latency: {format_duration(data.get('avg_miss_latency_ms', 0) / 1000)}")
        
        # Namespace breakdown if available
        namespace_metrics = metrics.get("namespace_metrics")
        if namespace_metrics:
            print("\n" + "=" * 60)
            print("NAMESPACE BREAKDOWN")
            print("=" * 60)
            
            for namespace, tiers in namespace_metrics.items():
                print(f"\n{namespace.upper()} Namespace:")
                for tier, data in tiers.items():
                    total_requests = data.get('total_requests', 0)
                    if total_requests > 0:
                        print(f"  {tier}: {total_requests:,} requests, {format_percentage(data.get('hit_rate'))} hit rate")
        
        # Alerts
        alerts = metrics.get("alerts", [])
        if alerts:
            print("\n" + "=" * 60)
            print("PERFORMANCE ALERTS")
            print("=" * 60)
            
            for alert in alerts:
                level_icon = {
                    "critical": "🔴",
                    "warning": "🟡", 
                    "info": "🔵"
                }.get(alert.get("level"), "⚪")
                
                print(f"\n{level_icon} {alert.get('level', 'unknown').upper()}: {alert.get('message')}")
                
                recommendations = alert.get("recommendations", [])
                if recommendations:
                    print("  Recommendations:")
                    for rec in recommendations:
                        print(f"    - {rec}")
        
        # General recommendations
        recommendations = metrics.get("recommendations", [])
        if recommendations:
            print("\n" + "=" * 60)
            print("OPTIMIZATION RECOMMENDATIONS")
            print("=" * 60)
            
            for i, rec in enumerate(recommendations, 1):
                print(f"{i}. {rec}")
        
        await monitor.close()
        
    except Exception as e:
        print(f"❌ Failed to show cache overview: {e}")
        logger.error("Failed to show cache overview", error=str(e))


async def show_performance_analysis(hours=24):
    """Show detailed performance analysis."""
    print(f"📈 Cache Performance Analysis ({hours} hours)\n")
    
    try:
        monitor = CacheMonitor()
        
        print("🔄 Analyzing performance trends...")
        analysis = await monitor.analyze_performance(hours=hours)
        
        if "error" in analysis:
            print(f"❌ Failed to analyze performance: {analysis['error']}")
            return
        
        print("=" * 60)
        print(f"PERFORMANCE ANALYSIS ({hours} HOURS)")
        print("=" * 60)
        
        print(f"Analysis Period: {hours} hours")
        print(f"Data Points: {analysis.get('data_points', 0)}")
        print(f"Analysis Time: {analysis.get('analysis_timestamp')}")
        
        # Trends
        trends = analysis.get("trends", {})
        if trends:
            print("\n📊 PERFORMANCE TRENDS:")
            print(f"  Hit Rate Trend: {trends.get('hit_rate_trend', 'unknown')}")
            print(f"  Latency Trend: {trends.get('latency_trend', 'unknown')}")
            print(f"  Request Volume Trend: {trends.get('request_volume_trend', 'unknown')}")
        
        # Patterns
        patterns = analysis.get("patterns", {})
        if patterns:
            print("\n🔍 USAGE PATTERNS:")
            peak_hours = patterns.get("peak_hours", [])
            if peak_hours:
                print(f"  Peak Hours: {', '.join(peak_hours)}")
            
            low_periods = patterns.get("low_activity_periods", [])
            if low_periods:
                print(f"  Low Activity: {', '.join(low_periods)}")
            
            effectiveness = patterns.get("cache_effectiveness_patterns", "unknown")
            print(f"  Cache Effectiveness: {effectiveness}")
        
        # Performance scores
        scores = analysis.get("performance_scores", {})
        if scores:
            print("\n⭐ PERFORMANCE SCORES:")
            print(f"  Overall Score: {scores.get('overall_score', 0):.1f}/100")
            print(f"  Hit Rate Score: {scores.get('hit_rate_score', 0):.1f}/100")
            print(f"  Latency Score: {scores.get('latency_score', 0):.1f}/100")
            print(f"  Consistency Score: {scores.get('consistency_score', 0):.1f}/100")
        
        # Optimization plan
        optimization_plan = analysis.get("optimization_plan", {})
        if optimization_plan:
            print("\n🎯 OPTIMIZATION PLAN:")
            
            priority_actions = optimization_plan.get("priority_actions", [])
            if priority_actions:
                print("  Priority Actions:")
                for action in priority_actions:
                    print(f"    - {action}")
            
            long_term = optimization_plan.get("long_term_improvements", [])
            if long_term:
                print("  Long-term Improvements:")
                for improvement in long_term:
                    print(f"    - {improvement}")
        
        await monitor.close()
        
    except Exception as e:
        print(f"❌ Failed to analyze performance: {e}")
        logger.error("Failed to analyze performance", error=str(e))


async def show_cache_info():
    """Show detailed cache information."""
    print("ℹ️  Detailed Cache Information\n")
    
    try:
        cache_manager = CacheTierManager()
        invalidator = CacheInvalidator(cache_manager)
        
        # Get cache info for different patterns
        patterns = [
            ("All Keys", "*"),
            ("Embeddings", "v1:embeddings:*"),
            ("Search Results", "v1:search:*"),
            ("Entities", "v1:entities:*"),
            ("Responses", "v1:responses:*"),
            ("Contexts", "v1:contexts:*")
        ]
        
        print("=" * 60)
        print("DETAILED CACHE INFORMATION")
        print("=" * 60)
        
        for name, pattern in patterns:
            print(f"\n{name}:")
            info = await invalidator.get_cache_info(pattern)
            
            if "error" in info:
                print(f"  Error: {info['error']}")
            else:
                print(f"  Total Keys: {info.get('total_keys', 0):,}")
                print(f"  Memory Usage: {format_bytes(info.get('total_memory', 0))}")
                
                namespaces = info.get('namespaces', {})
                if namespaces:
                    print("  Namespaces:")
                    for namespace, count in namespaces.items():
                        print(f"    - {namespace}: {count:,} keys")
        
        await cache_manager.close()
        
    except Exception as e:
        print(f"❌ Failed to show cache information: {e}")
        logger.error("Failed to show cache information", error=str(e))


async def optimize_cache():
    """Run cache optimization."""
    print("🔧 Running Cache Optimization\n")
    
    try:
        monitor = CacheMonitor()
        
        print("🔄 Analyzing current performance...")
        result = await monitor.optimize_cache_strategies()
        
        if "error" in result:
            print(f"❌ Optimization failed: {result['error']}")
            return
        
        print("=" * 60)
        print("CACHE OPTIMIZATION RESULTS")
        print("=" * 60)
        
        optimizations = result.get("optimizations_applied", [])
        
        if optimizations:
            print(f"Applied {len(optimizations)} optimizations:")
            
            for i, opt in enumerate(optimizations, 1):
                print(f"\n{i}. {opt.get('tier', 'Unknown')} Cache - {opt.get('optimization_type', 'unknown')}")
                print(f"   Action: {opt.get('action', 'unknown')}")
                print(f"   Previous Value: {opt.get('previous_value', 'unknown')}")
                print(f"   Expected Improvement: {opt.get('expected_improvement', 'unknown')}")
        else:
            print("✅ No optimizations needed - cache is performing well!")
        
        print(f"\nOptimization completed at: {result.get('optimization_timestamp')}")
        
        await monitor.close()
        
    except Exception as e:
        print(f"❌ Cache optimization failed: {e}")
        logger.error("Cache optimization failed", error=str(e))


async def export_metrics(output_file=None):
    """Export metrics to JSON file."""
    print("📤 Exporting Cache Metrics\n")
    
    try:
        monitor = CacheMonitor()
        
        print("🔄 Collecting comprehensive metrics...")
        metrics = await monitor.collect_metrics(window_count=6, include_namespaces=True)
        
        if "error" in metrics:
            print(f"❌ Failed to collect metrics: {metrics['error']}")
            return
        
        # Add additional context
        export_data = {
            "export_timestamp": datetime.now().isoformat(),
            "export_version": "1.0",
            "cache_metrics": metrics
        }
        
        # Determine output file
        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"cache_metrics_{timestamp}.json"
        
        # Write to file
        with open(output_file, 'w') as f:
            json.dump(export_data, f, indent=2, default=str)
        
        print(f"✅ Metrics exported to: {output_file}")
        print(f"📊 Data points: {metrics.get('metrics', {}).keys()}")
        print(f"📈 Insights: {len(metrics.get('insights', {}))}")
        print(f"🚨 Alerts: {len(metrics.get('alerts', []))}")
        
        await monitor.close()
        
    except Exception as e:
        print(f"❌ Failed to export metrics: {e}")
        logger.error("Failed to export metrics", error=str(e))


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Cache analytics and statistics for De Onderbuik v3",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "--overview",
        action="store_true",
        help="Show comprehensive cache overview"
    )
    
    parser.add_argument(
        "--performance",
        action="store_true",
        help="Show detailed performance analysis"
    )
    
    parser.add_argument(
        "--hours",
        type=int,
        default=24,
        help="Number of hours for performance analysis (default: 24)"
    )
    
    parser.add_argument(
        "--info",
        action="store_true",
        help="Show detailed cache information"
    )
    
    parser.add_argument(
        "--optimize",
        action="store_true",
        help="Run cache optimization"
    )
    
    parser.add_argument(
        "--export",
        action="store_true",
        help="Export metrics to JSON file"
    )
    
    parser.add_argument(
        "--output",
        type=str,
        help="Output file for metrics export"
    )
    
    args = parser.parse_args()
    
    # Configure logging
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Validate settings
    try:
        settings = get_settings()
        print(f"📋 Configuration loaded (Environment: {settings.environment})")
        print(f"🔧 Cache enabled: {settings.enable_caching}")
        if hasattr(settings, 'prometheus_enabled'):
            print(f"📊 Prometheus enabled: {settings.prometheus_enabled}")
        print()
    except Exception as e:
        print(f"❌ Configuration error: {e}")
        sys.exit(1)
    
    # Execute requested operation
    if args.overview:
        asyncio.run(show_cache_overview())
    elif args.performance:
        asyncio.run(show_performance_analysis(args.hours))
    elif args.info:
        asyncio.run(show_cache_info())
    elif args.optimize:
        asyncio.run(optimize_cache())
    elif args.export:
        asyncio.run(export_metrics(args.output))
    else:
        parser.print_help()
        print("\n💡 Examples:")
        print("  poetry run python scripts/cache_stats.py --overview")
        print("  poetry run python scripts/cache_stats.py --performance --hours 48")
        print("  poetry run python scripts/cache_stats.py --optimize")
        print("  poetry run python scripts/cache_stats.py --export --output my_metrics.json")


if __name__ == "__main__":
    main()
