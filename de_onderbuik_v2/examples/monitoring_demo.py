"""
Demonstration of Phase 7 Monitoring & Observability features.
Shows aesthetic logging, cost tracking, and real-time monitoring.
"""

import asyncio
import random
import json
from datetime import datetime
from typing import Dict, Any

from utils.enhanced_logging import (
    configure_global_logging, get_logger, 
    log_startup, log_request_start, log_request_end
)
from utils.cost_tracker import initialize_cost_tracker
from monitoring.cost_monitor import create_cost_monitor
from monitoring.metrics import initialize_metrics
from monitoring.dashboard import create_dashboard


async def simulate_api_calls(logger, cost_tracker, metrics_collector):
    """Simulate various API calls with costs and metrics."""
    
    services = ['openrouter', 'tavily', 'replicate', 'firestore']
    operations = ['chat_completion', 'search', 'object_detection', 'query']
    
    for i in range(20):
        request_id = f"req_{i:04d}"
        service = random.choice(services)
        operation = random.choice(operations)
        
        # Log request start
        log_request_start(request_id, f"/api/{operation}", "POST")
        
        # Simulate processing time
        duration_ms = random.uniform(100, 2000)
        await asyncio.sleep(duration_ms / 1000)
        
        # Simulate cost
        cost_usd = random.uniform(0.001, 0.050)
        
        # Log API call
        logger.log_api_call(
            service=service,
            operation=operation,
            request={
                "input": f"Sample {operation} request",
                "parameters": {"temperature": 0.7}
            },
            response={
                "output": f"Sample {operation} response",
                "metadata": {"tokens": random.randint(50, 500)}
            },
            duration_ms=duration_ms,
            cost_usd=cost_usd,
            request_id=request_id
        )
        
        # Track cost
        if service == 'openrouter':
            input_tokens = random.randint(100, 1000)
            output_tokens = random.randint(50, 500)
            cost_tracker.track_openrouter_usage(
                model="google/gemini-2.5-flash-lite",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                prompt=f"Sample prompt for request {request_id}",
                response=f"Sample response for request {request_id}",
                request_id=request_id
            )
        elif service == 'tavily':
            cost_tracker.track_search_api(
                service='tavily',
                query=f"Search query {i}",
                results=[{"title": "Result 1", "snippet": "Sample result"}],
                request_id=request_id
            )
        elif service == 'firestore':
            cost_tracker.track_firestore_operation(
                operation='read',
                document_count=random.randint(1, 10),
                is_write=False,
                collection='events',
                request_id=request_id
            )
        
        # Record metrics
        if metrics_collector:
            metrics_collector.record_api_cost(service, operation, cost_usd, request_id)
            metrics_collector.record_api_latency(service, operation, duration_ms / 1000)
        
        # Log request end
        status_code = random.choice([200, 200, 200, 400, 500])  # Mostly successful
        log_request_end(request_id, status_code, duration_ms)
        
        # Log cost summary
        logger.log_cost_summary(
            request_id=request_id,
            total_cost=cost_usd,
            service_breakdown={service: cost_usd},
            operation_count=1
        )
        
        # Occasionally log errors
        if random.random() < 0.1:  # 10% chance
            logger.log_error(
                error_type="api_timeout",
                error_message=f"Timeout occurred for {service} {operation}",
                context={
                    "service": service,
                    "operation": operation,
                    "duration_ms": duration_ms,
                    "timeout_threshold": 5000
                },
                request_id=request_id
            )
        
        # Log workflow steps occasionally
        if random.random() < 0.3:  # 30% chance
            logger.log_workflow_step(
                workflow="image_processing",
                step=f"step_{random.randint(1, 5)}",
                input_data={"image_url": f"https://example.com/image_{i}.jpg"},
                output_data={"entities": [{"name": f"Entity_{i}", "type": "PERSON"}]},
                duration_ms=duration_ms * 0.8,
                request_id=request_id
            )


async def simulate_llm_interactions(logger, cost_tracker):
    """Simulate LLM interactions with various scenarios."""
    
    models = ["google/gemini-2.5-flash-lite", "anthropic/claude-3-haiku", "openai/gpt-4o-mini"]
    request_types = ["entity_extraction", "multimodal_analysis", "query_processing"]
    
    for i in range(10):
        request_id = f"llm_req_{i:04d}"
        model = random.choice(models)
        request_type = random.choice(request_types)
        
        # Generate realistic token counts
        input_tokens = random.randint(200, 2000)
        output_tokens = random.randint(100, 800)
        
        # Calculate cost (simplified)
        cost_per_input_token = 0.00001
        cost_per_output_token = 0.00003
        total_cost = (input_tokens * cost_per_input_token) + (output_tokens * cost_per_output_token)
        
        # Create realistic prompts and responses
        prompts = {
            "entity_extraction": f"Extract named entities from this event description: Event {i} with various performers and venues.",
            "multimodal_analysis": f"Analyze this poster image and extract event information. Image contains text and graphics for event {i}.",
            "query_processing": f"Process this user query: 'Find electronic music events this weekend under €30 in Amsterdam'"
        }
        
        responses = {
            "entity_extraction": json.dumps({
                "entities": [
                    {"name": f"Artist_{i}", "type": "PERSON", "role": "performer"},
                    {"name": f"Venue_{i}", "type": "LOCATION", "role": "venue"}
                ]
            }),
            "multimodal_analysis": json.dumps({
                "event_name": f"Electronic Night {i}",
                "date": "2024-12-25T20:00:00Z",
                "venue": {"name": f"Club_{i}", "address": "Amsterdam"},
                "price": {"amount": 25, "currency": "EUR"}
            }),
            "query_processing": json.dumps({
                "intent": "structured_search",
                "filters": {"max_price": 30, "city": "Amsterdam", "category": "electronic"}
            })
        }
        
        prompt = prompts.get(request_type, f"Generic prompt for {request_type}")
        response = responses.get(request_type, f"Generic response for {request_type}")
        
        # Log LLM interaction
        logger.log_llm_interaction(
            model=model,
            prompt=prompt,
            response=response,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=total_cost,
            request_id=request_id
        )
        
        # Track cost
        cost_tracker.track_openrouter_usage(
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            prompt=prompt,
            response=response,
            request_id=request_id,
            metadata={"request_type": request_type}
        )
        
        await asyncio.sleep(0.5)  # Brief pause between interactions


async def demonstrate_monitoring_features():
    """Demonstrate all monitoring features."""
    
    print("🚀 Starting De Onderbuik v2 Monitoring Demonstration")
    print("=" * 60)
    
    # Configure enhanced logging
    logger = configure_global_logging(
        level="DEBUG",
        environment="development",
        log_dir="logs",
        use_colors=True,
        use_emojis=True
    )
    
    # Log startup
    log_startup("monitoring-demo", "2.0.0", "development")
    
    # Initialize monitoring components
    cost_tracker = initialize_cost_tracker(logger)
    metrics_collector = initialize_metrics(logger)
    
    # Set system info
    metrics_collector.set_system_info("2.0.0", "development", "demo")
    
    logger.log_structured("info", "system_event", {
        "message": "Monitoring components initialized",
        "components": ["cost_tracker", "metrics_collector", "enhanced_logging"]
    })
    
    # Create cost monitor
    cost_monitor = create_cost_monitor(cost_tracker, logger)
    
    # Configure cost thresholds for demo
    cost_monitor.configure_threshold("demo_request_high", 0.05, 0)  # Per request
    cost_monitor.configure_threshold("demo_minute_high", 0.20, 1)   # Per minute
    
    print("\n💰 Configured cost thresholds:")
    print("  - Per request: $0.05")
    print("  - Per minute: $0.20")
    
    # Demonstrate various logging scenarios
    print("\n📝 Demonstrating enhanced logging features...")
    
    # Success logging
    logger.log_success("System initialization completed successfully")
    
    # Performance metrics
    logger.log_performance_metric(
        metric_name="startup_time",
        value=2.5,
        unit="seconds",
        tags={"component": "monitoring_system"}
    )
    
    # Security event
    logger.log_security_event(
        event_type="authentication_attempt",
        details={"user": "demo_user", "success": True, "method": "api_key"}
    )
    
    # Cache operations
    logger.log_cache_operation(
        operation="get",
        cache_type="image_hash",
        hit=True,
        key="img_abc123_hash"
    )
    
    print("\n🔄 Simulating API calls and LLM interactions...")
    
    # Run simulations concurrently
    await asyncio.gather(
        simulate_api_calls(logger, cost_tracker, metrics_collector),
        simulate_llm_interactions(logger, cost_tracker)
    )
    
    # Check for cost threshold violations
    print("\n🚨 Checking for cost threshold violations...")
    alerts = await cost_monitor.check_time_window_costs()
    
    if alerts:
        print(f"Found {len(alerts)} cost threshold violations:")
        for alert in alerts:
            print(f"  - {alert.threshold_name}: ${alert.actual_cost:.4f} > ${alert.threshold_cost:.4f}")
    else:
        print("No cost threshold violations detected")
    
    # Generate cost analytics
    print("\n📊 Generating cost analytics...")
    analytics = cost_monitor.get_cost_analytics(hours=1)
    
    print(f"Cost Analytics (Last Hour):")
    print(f"  Total Cost: ${analytics['total_cost_usd']:.4f}")
    print(f"  Total Requests: {analytics['request_count']}")
    print(f"  Average per Request: ${analytics['average_cost_per_request']:.4f}")
    
    # Service breakdown
    service_breakdown = analytics.get('service_breakdown', {})
    if service_breakdown:
        print(f"  Service Breakdown:")
        for service, cost in sorted(service_breakdown.items(), key=lambda x: x[1], reverse=True):
            percentage = (cost / analytics['total_cost_usd'] * 100) if analytics['total_cost_usd'] > 0 else 0
            print(f"    {service}: ${cost:.4f} ({percentage:.1f}%)")
    
    # Cost optimization analysis
    print("\n💡 Generating optimization recommendations...")
    from monitoring.cost_monitor import create_optimization_analyzer
    
    optimizer = create_optimization_analyzer(cost_tracker, logger)
    optimization_analysis = optimizer.analyze_cost_patterns(hours=1)
    
    recommendations = optimization_analysis.get('recommendations', [])
    if recommendations:
        print("Optimization Recommendations:")
        for i, rec in enumerate(recommendations, 1):
            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(rec['priority'], "ℹ️")
            print(f"  {i}. {priority_emoji} {rec['message']}")
            print(f"     💡 {rec['suggestion']}")
    else:
        print("No optimization recommendations at this time")
    
    # Demonstrate progress panel (development only)
    progress_items = [
        "Initialize monitoring system",
        "Configure cost tracking", 
        "Simulate API calls",
        "Analyze cost patterns",
        "Generate recommendations"
    ]
    completed = [True, True, True, True, True]
    
    progress_panel = logger.create_progress_panel(
        "Demo Progress", 
        progress_items, 
        completed
    )
    print(f"\n{progress_panel}")
    
    # Log final summary
    logger.log_structured("info", "system_event", {
        "message": "Monitoring demonstration completed",
        "total_cost_usd": analytics['total_cost_usd'],
        "total_requests": analytics['request_count'],
        "alerts_generated": len(alerts),
        "recommendations_count": len(recommendations),
        "demo_duration_seconds": 30  # Approximate
    })
    
    print("\n✅ Monitoring demonstration completed!")
    print("\nKey Features Demonstrated:")
    print("  🎨 Aesthetic logging with colors and emojis")
    print("  💰 Real-time cost tracking and alerts")
    print("  📊 Performance metrics collection")
    print("  🔍 Cost optimization analysis")
    print("  📝 Structured logging for all events")
    print("  🚨 Threshold-based alerting")
    
    print(f"\n📁 Log files created in: logs/")
    print("  - de_onderbuik.log (main log file)")
    print("  - Check console output for colorful logs")
    
    return {
        "total_cost": analytics['total_cost_usd'],
        "total_requests": analytics['request_count'],
        "alerts": len(alerts),
        "recommendations": len(recommendations)
    }


if __name__ == "__main__":
    # Run the demonstration
    results = asyncio.run(demonstrate_monitoring_features())
    
    print(f"\n📋 Demo Results Summary:")
    print(f"  Total Cost: ${results['total_cost']:.4f}")
    print(f"  Total Requests: {results['total_requests']}")
    print(f"  Alerts Generated: {results['alerts']}")
    print(f"  Recommendations: {results['recommendations']}")
