"""
CLI tool for De Onderbuik v2 monitoring and observability.
"""

import asyncio
import click
import json
from datetime import datetime, timedelta
from pathlib import Path

from utils.enhanced_logging import configure_global_logging, get_logger, log_startup
from utils.cost_tracker import initialize_cost_tracker
from monitoring.cost_monitor import create_cost_monitor, create_optimization_analyzer
from monitoring.metrics import initialize_metrics
from monitoring.log_aggregator import create_log_aggregator
from monitoring.dashboard import create_dashboard


@click.group()
@click.option('--environment', '-e', default='development', 
              type=click.Choice(['development', 'staging', 'production']),
              help='Environment to run in')
@click.option('--log-level', '-l', default='DEBUG',
              type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR']),
              help='Logging level')
@click.option('--no-colors', is_flag=True, help='Disable colored output')
@click.option('--no-emojis', is_flag=True, help='Disable emojis')
@click.pass_context
def cli(ctx, environment, log_level, no_colors, no_emojis):
    """De Onderbuik v2 Monitoring CLI."""
    ctx.ensure_object(dict)
    
    # Configure logging
    logger = configure_global_logging(
        level=log_level,
        environment=environment,
        log_dir="logs",
        use_colors=not no_colors,
        use_emojis=not no_emojis
    )
    
    # Store context
    ctx.obj['environment'] = environment
    ctx.obj['logger'] = logger
    ctx.obj['log_level'] = log_level
    
    # Log startup
    log_startup("monitoring-cli", "2.0.0", environment)


@cli.command()
@click.option('--interval', '-i', default=5, help='Update interval in seconds')
@click.pass_context
def dashboard(ctx, interval):
    """Start the real-time monitoring dashboard."""
    logger = ctx.obj['logger']
    
    logger.log_structured("info", "system_event", {
        "message": "Starting monitoring dashboard",
        "update_interval": interval
    })
    
    async def run_dashboard():
        # Initialize monitoring components
        cost_tracker = initialize_cost_tracker(logger)
        metrics_collector = initialize_metrics(logger)
        log_aggregator = create_log_aggregator("logs/de_onderbuik.log", logger)
        
        cost_monitor = create_cost_monitor(cost_tracker, logger)
        dashboard_instance = create_dashboard(cost_monitor, metrics_collector, log_aggregator)
        
        # Start dashboard
        await dashboard_instance.start_dashboard(update_interval=interval)
    
    try:
        asyncio.run(run_dashboard())
    except KeyboardInterrupt:
        logger.log_structured("info", "system_event", {
            "message": "Dashboard stopped by user"
        })


@cli.command()
@click.option('--hours', '-h', default=24, help='Hours of data to analyze')
@click.option('--output', '-o', help='Output file for analysis results')
@click.pass_context
def analyze_costs(ctx, hours, output):
    """Analyze cost patterns and generate optimization recommendations."""
    logger = ctx.obj['logger']
    
    logger.log_structured("info", "system_event", {
        "message": "Starting cost analysis",
        "hours": hours,
        "output_file": output
    })
    
    # Initialize components
    cost_tracker = initialize_cost_tracker(logger)
    optimizer = create_optimization_analyzer(cost_tracker, logger)
    
    # Run analysis
    analysis = optimizer.analyze_cost_patterns(hours=hours)
    
    # Display results
    click.echo(f"\n💰 Cost Analysis Report ({hours} hours)")
    click.echo("=" * 50)
    
    total_cost = analysis['analysis']['total_cost']
    request_count = analysis['analysis']['request_count']
    
    click.echo(f"Total Cost: ${total_cost:.4f}")
    click.echo(f"Total Requests: {request_count}")
    click.echo(f"Average Cost per Request: ${total_cost/request_count:.4f}" if request_count > 0 else "No requests")
    
    # Service breakdown
    service_analysis = analysis['analysis']['service_analysis']
    if service_analysis:
        click.echo(f"\n🔍 Service Breakdown:")
        for service, stats in service_analysis.items():
            click.echo(f"  {service}: ${stats['total_cost']:.4f} ({stats['request_count']} requests)")
    
    # Recommendations
    recommendations = analysis['recommendations']
    if recommendations:
        click.echo(f"\n💡 Optimization Recommendations:")
        for i, rec in enumerate(recommendations, 1):
            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(rec['priority'], "ℹ️")
            click.echo(f"  {i}. {priority_emoji} {rec['message']}")
            click.echo(f"     💡 {rec['suggestion']}")
    
    # Save to file if requested
    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(analysis, f, indent=2)
        
        click.echo(f"\n💾 Analysis saved to: {output}")
    
    logger.log_structured("info", "system_event", {
        "message": "Cost analysis completed",
        "total_cost_usd": total_cost,
        "recommendations_count": len(recommendations)
    })


@cli.command()
@click.option('--hours', '-h', default=24, help='Hours of logs to query')
@click.option('--level', help='Filter by log level')
@click.option('--event', help='Filter by event type')
@click.option('--service', help='Filter by service')
@click.option('--request-id', help='Filter by request ID')
@click.option('--contains', help='Search for text in logs')
@click.option('--limit', default=50, help='Maximum number of results')
@click.option('--export', help='Export results to file')
@click.pass_context
def query_logs(ctx, hours, level, event, service, request_id, contains, limit, export):
    """Query and analyze logs."""
    logger = ctx.obj['logger']
    
    # Initialize log aggregator
    log_aggregator = create_log_aggregator("logs/de_onderbuik.log", logger)
    
    # Create query
    from monitoring.log_aggregator import LogQuery
    
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(hours=hours)
    
    query = LogQuery(
        start_time=start_time,
        end_time=end_time,
        level=level,
        event_type=event,
        service=service,
        request_id=request_id,
        contains_text=contains,
        limit=limit
    )
    
    # Execute query
    results = log_aggregator.query_logs(query)
    
    click.echo(f"\n📝 Log Query Results ({len(results)} entries)")
    click.echo("=" * 50)
    
    # Display results
    for log_entry in results:
        timestamp = log_entry.get('timestamp', '')
        time_str = timestamp[11:19] if len(timestamp) > 19 else timestamp
        
        level_str = log_entry.get('level', 'INFO')
        event_str = log_entry.get('event', 'unknown')
        
        # Color coding based on level
        level_colors = {
            'DEBUG': 'dim',
            'INFO': 'blue',
            'WARNING': 'yellow', 
            'ERROR': 'red',
            'CRITICAL': 'bright_red'
        }
        
        level_color = level_colors.get(level_str, 'white')
        
        click.echo(f"[{time_str}] ", nl=False)
        click.secho(f"{level_str:8}", fg=level_color, nl=False)
        click.echo(f" {event_str:15} ", nl=False)
        
        # Display key information
        if 'service' in log_entry:
            click.echo(f"[{log_entry['service']}] ", nl=False)
        
        if 'cost_usd' in log_entry:
            click.secho(f"${log_entry['cost_usd']:.4f} ", fg='green', nl=False)
        
        message = log_entry.get('message', str(log_entry.get('event', '')))
        click.echo(message[:80] + "..." if len(message) > 80 else message)
    
    # Export if requested
    if export:
        exported = log_aggregator.export_logs_json(query, export)
        click.echo(f"\n💾 Results exported to: {export}")
    
    logger.log_structured("info", "system_event", {
        "message": "Log query completed",
        "results_count": len(results),
        "query_filters": {
            "hours": hours,
            "level": level,
            "event": event,
            "service": service
        }
    })


@cli.command()
@click.option('--hours', '-h', default=24, help='Hours of data to analyze')
@click.pass_context
def system_health(ctx, hours):
    """Show system health overview."""
    logger = ctx.obj['logger']
    
    # Initialize components
    cost_tracker = initialize_cost_tracker(logger)
    log_aggregator = create_log_aggregator("logs/de_onderbuik.log", logger)
    
    cost_monitor = create_cost_monitor(cost_tracker, logger)
    
    click.echo(f"\n🏥 System Health Report ({hours} hours)")
    click.echo("=" * 50)
    
    # Cost analytics
    cost_analytics = cost_monitor.get_cost_analytics(hours=hours)
    total_cost = cost_analytics['total_cost_usd']
    request_count = cost_analytics['request_count']
    
    click.echo(f"💰 Cost Health:")
    click.echo(f"  Total Cost: ${total_cost:.4f}")
    click.echo(f"  Requests: {request_count}")
    click.echo(f"  Avg per Request: ${total_cost/request_count:.4f}" if request_count > 0 else "  No requests")
    
    # Log statistics
    log_stats = log_aggregator.get_log_stats(hours=hours)
    
    click.echo(f"\n📊 Log Health:")
    click.echo(f"  Total Entries: {log_stats.total_entries}")
    click.echo(f"  Errors: {log_stats.error_count}")
    click.echo(f"  Warnings: {log_stats.warning_count}")
    click.echo(f"  Error Rate: {log_stats.error_count/log_stats.total_entries*100:.2f}%" if log_stats.total_entries > 0 else "  No logs")
    
    # Error analysis
    if log_stats.error_count > 0:
        error_analysis = log_aggregator.analyze_error_patterns(hours=hours)
        click.echo(f"\n🚨 Error Analysis:")
        
        error_types = error_analysis['error_types']
        for error_type, count in list(error_types.items())[:5]:
            click.echo(f"  {error_type}: {count}")
    
    # Service breakdown
    service_breakdown = cost_analytics.get('service_breakdown', {})
    if service_breakdown:
        click.echo(f"\n🔧 Service Usage:")
        for service, cost in sorted(service_breakdown.items(), key=lambda x: x[1], reverse=True):
            percentage = (cost / total_cost * 100) if total_cost > 0 else 0
            click.echo(f"  {service}: ${cost:.4f} ({percentage:.1f}%)")
    
    logger.log_structured("info", "system_event", {
        "message": "System health report generated",
        "total_cost_usd": total_cost,
        "error_count": log_stats.error_count,
        "request_count": request_count
    })


@cli.command()
@click.option('--port', '-p', default=8001, help='Metrics server port')
@click.pass_context
def metrics_server(ctx, port):
    """Start Prometheus metrics server."""
    logger = ctx.obj['logger']
    
    # Initialize metrics
    metrics_collector = initialize_metrics(logger)
    
    # Start server
    metrics_collector.start_metrics_server(port)
    
    click.echo(f"📊 Metrics server started on port {port}")
    click.echo(f"Visit http://localhost:{port}/metrics for Prometheus metrics")
    click.echo("Press Ctrl+C to stop...")
    
    try:
        # Keep running
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        logger.log_structured("info", "system_event", {
            "message": "Metrics server stopped"
        })


if __name__ == '__main__':
    cli()
