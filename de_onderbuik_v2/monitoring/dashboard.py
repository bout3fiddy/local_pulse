"""
Real-time monitoring dashboard for De Onderbuik v2.
Provides visual monitoring of costs, performance, and system health.
"""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from collections import deque

try:
    from rich.console import Console
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
    from rich.columns import Columns
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.layout import Layout
    from rich.text import Text
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False
    # Fallback classes for when Rich is not available
    class Layout:
        def __init__(self): pass
        def split_column(self, *args): pass
        def split_row(self, *args): pass
        def __getitem__(self, key): return self
        def update(self, content): pass
    
    class Panel:
        def __init__(self, *args, **kwargs): pass
    
    class Table:
        def __init__(self, *args, **kwargs): pass
        def add_column(self, *args, **kwargs): pass
        def add_row(self, *args, **kwargs): pass
    
    class Text:
        def __init__(self, *args, **kwargs): pass
        def append(self, *args, **kwargs): pass

from utils.enhanced_logging import get_logger
from monitoring.cost_monitor import RealTimeCostMonitor
from monitoring.metrics import MetricsCollector
from monitoring.log_aggregator import LogAggregator


@dataclass
class SystemHealth:
    """System health status."""
    status: str  # healthy, degraded, unhealthy
    uptime_seconds: float
    active_requests: int
    error_rate_percent: float
    avg_response_time_ms: float
    memory_usage_mb: float
    cost_last_hour_usd: float


class MonitoringDashboard:
    """Real-time monitoring dashboard with rich visuals."""
    
    def __init__(self, cost_monitor: RealTimeCostMonitor, 
                 metrics_collector: Optional[MetricsCollector] = None,
                 log_aggregator: Optional[LogAggregator] = None):
        
        self.cost_monitor = cost_monitor
        self.metrics_collector = metrics_collector
        self.log_aggregator = log_aggregator
        self.logger = get_logger("dashboard")
        
        self.console = Console() if RICH_AVAILABLE else None
        self.start_time = datetime.utcnow()
        
        # Real-time data buffers
        self.cost_history = deque(maxlen=60)  # Last 60 data points
        self.latency_history = deque(maxlen=60)
        self.request_count_history = deque(maxlen=60)
        
        self.active_requests = 0
        self.total_requests = 0
        self.error_count = 0
        
        # Dashboard state
        self.is_running = False
        self.update_interval = 5  # seconds
        
    async def start_dashboard(self, update_interval: int = 5):
        """Start the real-time dashboard."""
        if not RICH_AVAILABLE:
            self.logger.log_error(
                "dashboard_unavailable",
                "Rich library not available. Dashboard disabled.",
                {"rich_available": False}
            )
            return
        
        self.update_interval = update_interval
        self.is_running = True
        
        self.logger.log_structured("info", "system_event", {
            "message": "Monitoring dashboard started",
            "update_interval_seconds": update_interval
        })
        
        # Create layout
        layout = self._create_layout()
        
        with Live(layout, console=self.console, refresh_per_second=1) as live:
            while self.is_running:
                try:
                    # Update data
                    await self._update_data()
                    
                    # Update dashboard
                    layout = self._create_layout()
                    live.update(layout)
                    
                    await asyncio.sleep(update_interval)
                    
                except KeyboardInterrupt:
                    self.logger.log_structured("info", "system_event", {
                        "message": "Dashboard stopped by user"
                    })
                    break
                except Exception as e:
                    self.logger.log_error(
                        "dashboard_error",
                        str(e),
                        {"update_interval": update_interval}
                    )
                    await asyncio.sleep(update_interval)
    
    def _create_layout(self) -> Layout:
        """Create dashboard layout."""
        layout = Layout()
        
        # Split into header and main content
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="main")
        )
        
        # Header with system status
        layout["header"].update(self._create_header())
        
        # Main content split into sections
        layout["main"].split_row(
            Layout(name="left"),
            Layout(name="right")
        )
        
        # Left side: Cost and Performance
        layout["left"].split_column(
            Layout(name="costs", ratio=2),
            Layout(name="performance", ratio=2),
            Layout(name="requests", ratio=1)
        )
        
        # Right side: Logs and Alerts
        layout["right"].split_column(
            Layout(name="health", ratio=1),
            Layout(name="recent_logs", ratio=2),
            Layout(name="alerts", ratio=1)
        )
        
        # Populate sections
        layout["costs"].update(self._create_cost_panel())
        layout["performance"].update(self._create_performance_panel())
        layout["requests"].update(self._create_requests_panel())
        layout["health"].update(self._create_health_panel())
        layout["recent_logs"].update(self._create_logs_panel())
        layout["alerts"].update(self._create_alerts_panel())
        
        return layout
    
    def _create_header(self) -> Panel:
        """Create header panel with system overview."""
        uptime = datetime.utcnow() - self.start_time
        uptime_str = f"{int(uptime.total_seconds() // 3600)}h {int((uptime.total_seconds() % 3600) // 60)}m"
        
        # System status
        health = self._get_system_health()
        status_color = {
            "healthy": "green",
            "degraded": "yellow", 
            "unhealthy": "red"
        }.get(health.status, "white")
        
        header_text = Text()
        header_text.append("🚀 De Onderbuik v2 Monitoring Dashboard", style="bold blue")
        header_text.append(f" | Status: ", style="white")
        header_text.append(f"{health.status.upper()}", style=f"bold {status_color}")
        header_text.append(f" | Uptime: {uptime_str}", style="white")
        header_text.append(f" | Active: {health.active_requests}", style="cyan")
        header_text.append(f" | Total: {self.total_requests}", style="white")
        
        return Panel(header_text, box=box.HEAVY)
    
    def _create_cost_panel(self) -> Panel:
        """Create cost monitoring panel."""
        # Get recent cost data
        analytics = self.cost_monitor.get_cost_analytics(hours=1)
        
        table = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
        table.add_column("💰 Cost Metrics", style="cyan")
        table.add_column("Value", style="white")
        table.add_column("Trend", style="green")
        
        # Add cost metrics
        total_cost = analytics.get('total_cost_usd', 0.0)
        avg_per_request = analytics.get('average_cost_per_request', 0.0)
        request_count = analytics.get('request_count', 0)
        
        table.add_row(
            "Last Hour Total",
            f"${total_cost:.4f}",
            self._get_trend_indicator(len(self.cost_history), target=50)
        )
        table.add_row(
            "Avg per Request", 
            f"${avg_per_request:.4f}",
            "📊"
        )
        table.add_row(
            "Request Count",
            str(request_count),
            "📈" if request_count > 0 else "📉"
        )
        
        # Service breakdown
        service_breakdown = analytics.get('service_breakdown', {})
        if service_breakdown:
            table.add_row("", "", "")  # Separator
            table.add_row("Service Breakdown", "", "")
            for service, cost in sorted(service_breakdown.items(), key=lambda x: x[1], reverse=True):
                percentage = (cost / total_cost * 100) if total_cost > 0 else 0
                table.add_row(
                    f"  {service}",
                    f"${cost:.4f}",
                    f"{percentage:.1f}%"
                )
        
        return Panel(table, title="💰 Cost Tracking", border_style="yellow")
    
    def _create_performance_panel(self) -> Panel:
        """Create performance metrics panel."""
        table = Table(show_header=True, header_style="bold cyan", box=box.SIMPLE)
        table.add_column("📊 Performance", style="cyan")
        table.add_column("Current", style="white")
        table.add_column("Status", style="green")
        
        # Calculate current metrics
        avg_latency = sum(self.latency_history) / len(self.latency_history) if self.latency_history else 0
        error_rate = (self.error_count / self.total_requests * 100) if self.total_requests > 0 else 0
        
        # Add performance metrics
        table.add_row(
            "Avg Response Time",
            f"{avg_latency:.2f}ms",
            "🟢" if avg_latency < 1000 else "🟡" if avg_latency < 5000 else "🔴"
        )
        table.add_row(
            "Error Rate",
            f"{error_rate:.2f}%",
            "🟢" if error_rate < 1 else "🟡" if error_rate < 5 else "🔴"
        )
        table.add_row(
            "Active Requests",
            str(self.active_requests),
            "🟢" if self.active_requests < 10 else "🟡" if self.active_requests < 50 else "🔴"
        )
        
        # Memory usage (placeholder - would integrate with actual monitoring)
        memory_mb = 150.5  # Placeholder
        table.add_row(
            "Memory Usage",
            f"{memory_mb:.1f} MB",
            "🟢" if memory_mb < 500 else "🟡" if memory_mb < 1000 else "🔴"
        )
        
        return Panel(table, title="📊 Performance Metrics", border_style="cyan")
    
    def _create_requests_panel(self) -> Panel:
        """Create requests overview panel."""
        # Recent request activity
        recent_requests = sum(list(self.request_count_history)[-10:])  # Last 10 data points
        
        text = Text()
        text.append("📈 Request Activity (Last 10 intervals)\n", style="bold white")
        text.append(f"Recent Requests: {recent_requests}\n", style="cyan")
        text.append(f"Requests/min: {recent_requests * (60 // self.update_interval)}\n", style="white")
        
        # Simple ASCII chart of request history
        if self.request_count_history:
            max_requests = max(self.request_count_history) if self.request_count_history else 1
            chart_line = ""
            for count in list(self.request_count_history)[-20:]:  # Last 20 points
                height = int((count / max_requests) * 8) if max_requests > 0 else 0
                chart_line += "▁▂▃▄▅▆▇█"[min(height, 7)]
            text.append(f"Chart: {chart_line}", style="green")
        
        return Panel(text, title="📈 Request Activity", border_style="green")
    
    def _create_health_panel(self) -> Panel:
        """Create system health panel."""
        health = self._get_system_health()
        
        # Health indicators
        indicators = []
        indicators.append(("🔋 System", health.status.title(), self._get_status_color(health.status)))
        indicators.append(("⏱️ Response", f"{health.avg_response_time_ms:.0f}ms", 
                          self._get_latency_color(health.avg_response_time_ms)))
        indicators.append(("💸 Cost/Hour", f"${health.cost_last_hour_usd:.3f}",
                          self._get_cost_color(health.cost_last_hour_usd)))
        indicators.append(("🚨 Error Rate", f"{health.error_rate_percent:.1f}%",
                          self._get_error_rate_color(health.error_rate_percent)))
        
        text = Text()
        for icon_name, value, color in indicators:
            text.append(f"{icon_name}: ", style="white")
            text.append(f"{value}\n", style=color)
        
        return Panel(text, title="🏥 System Health", border_style="blue")
    
    def _create_logs_panel(self) -> Panel:
        """Create recent logs panel."""
        if not self.log_aggregator:
            return Panel("Log aggregator not available", title="📝 Recent Logs")
        
        # Get recent logs
        from monitoring.log_aggregator import LogQuery
        query = LogQuery(
            start_time=datetime.utcnow() - timedelta(minutes=10),
            limit=10
        )
        
        recent_logs = self.log_aggregator.query_logs(query)
        
        table = Table(show_header=True, header_style="bold white", box=box.SIMPLE)
        table.add_column("Time", width=8)
        table.add_column("Level", width=8)
        table.add_column("Event", width=15)
        table.add_column("Message", width=30)
        
        for log in recent_logs[-5:]:  # Show last 5 logs
            timestamp = log.get('timestamp', '')
            time_str = timestamp[11:19] if len(timestamp) > 19 else timestamp
            
            level = log.get('level', 'INFO')
            level_color = {
                'DEBUG': 'dim white',
                'INFO': 'blue',
                'WARNING': 'yellow',
                'ERROR': 'red',
                'CRITICAL': 'bold red'
            }.get(level, 'white')
            
            event = log.get('event', 'unknown')[:15]
            message = str(log.get('message', ''))[:30]
            
            table.add_row(
                time_str,
                Text(level, style=level_color),
                event,
                message
            )
        
        return Panel(table, title="📝 Recent Logs", border_style="white")
    
    def _create_alerts_panel(self) -> Panel:
        """Create alerts panel."""
        # Get recent alerts from cost monitor
        recent_alerts = self.cost_monitor.alerts_history[-5:]  # Last 5 alerts
        
        if not recent_alerts:
            text = Text("✅ No recent alerts", style="green")
        else:
            text = Text()
            for alert in recent_alerts:
                alert_time = alert.timestamp.strftime('%H:%M:%S')
                text.append(f"🚨 {alert_time}: ", style="red")
                text.append(f"{alert.threshold_name}\n", style="white")
                text.append(f"   ${alert.actual_cost:.4f} > ${alert.threshold_cost:.4f}\n", style="yellow")
        
        return Panel(text, title="🚨 Recent Alerts", border_style="red")
    
    async def _update_data(self):
        """Update dashboard data."""
        current_time = datetime.utcnow()
        
        # Update cost history
        analytics = self.cost_monitor.get_cost_analytics(hours=1)
        current_cost = analytics.get('total_cost_usd', 0.0)
        self.cost_history.append(current_cost)
        
        # Update request count (placeholder - would integrate with actual metrics)
        current_requests = analytics.get('request_count', 0)
        self.request_count_history.append(current_requests)
        
        # Update latency (placeholder)
        current_latency = 250.0  # Would get from actual metrics
        self.latency_history.append(current_latency)
        
        # Check for cost threshold violations
        await self.cost_monitor.check_time_window_costs()
    
    def _get_system_health(self) -> SystemHealth:
        """Calculate current system health."""
        uptime = (datetime.utcnow() - self.start_time).total_seconds()
        
        # Calculate error rate
        error_rate = (self.error_count / self.total_requests * 100) if self.total_requests > 0 else 0
        
        # Calculate average response time
        avg_response_time = sum(self.latency_history) / len(self.latency_history) if self.latency_history else 0
        
        # Get cost for last hour
        analytics = self.cost_monitor.get_cost_analytics(hours=1)
        cost_last_hour = analytics.get('total_cost_usd', 0.0)
        
        # Determine overall health status
        if error_rate > 5 or avg_response_time > 5000:
            status = "unhealthy"
        elif error_rate > 1 or avg_response_time > 2000:
            status = "degraded"
        else:
            status = "healthy"
        
        return SystemHealth(
            status=status,
            uptime_seconds=uptime,
            active_requests=self.active_requests,
            error_rate_percent=error_rate,
            avg_response_time_ms=avg_response_time,
            memory_usage_mb=150.5,  # Placeholder
            cost_last_hour_usd=cost_last_hour
        )
    
    def _get_trend_indicator(self, current_value: int, target: int) -> str:
        """Get trend indicator emoji."""
        if current_value > target * 1.1:
            return "📈"
        elif current_value < target * 0.9:
            return "📉"
        else:
            return "📊"
    
    def _get_status_color(self, status: str) -> str:
        """Get color for status."""
        return {
            "healthy": "green",
            "degraded": "yellow",
            "unhealthy": "red"
        }.get(status, "white")
    
    def _get_latency_color(self, latency_ms: float) -> str:
        """Get color for latency value."""
        if latency_ms < 1000:
            return "green"
        elif latency_ms < 3000:
            return "yellow"
        else:
            return "red"
    
    def _get_cost_color(self, cost_usd: float) -> str:
        """Get color for cost value."""
        if cost_usd < 1.0:
            return "green"
        elif cost_usd < 5.0:
            return "yellow"
        else:
            return "red"
    
    def _get_error_rate_color(self, error_rate: float) -> str:
        """Get color for error rate."""
        if error_rate < 1.0:
            return "green"
        elif error_rate < 5.0:
            return "yellow"
        else:
            return "red"
    
    def stop_dashboard(self):
        """Stop the dashboard."""
        self.is_running = False
        self.logger.log_structured("info", "system_event", {
            "message": "Monitoring dashboard stopped"
        })
    
    def update_request_count(self, active: int, total: int, errors: int):
        """Update request counters."""
        self.active_requests = active
        self.total_requests = total
        self.error_count = errors


def create_dashboard(cost_monitor: RealTimeCostMonitor,
                    metrics_collector: Optional[MetricsCollector] = None,
                    log_aggregator: Optional[LogAggregator] = None) -> MonitoringDashboard:
    """Factory function to create monitoring dashboard."""
    return MonitoringDashboard(cost_monitor, metrics_collector, log_aggregator)
