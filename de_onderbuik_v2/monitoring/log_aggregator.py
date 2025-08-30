"""
Log aggregation and analysis for monitoring and debugging.
"""

import json
import gzip
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Iterator, Tuple
from pathlib import Path
from collections import defaultdict, Counter
from dataclasses import dataclass
import re

from utils.logging_config import StructuredLogger


@dataclass
class LogQuery:
    """Log query parameters."""
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    level: Optional[str] = None
    event_type: Optional[str] = None
    service: Optional[str] = None
    request_id: Optional[str] = None
    workflow: Optional[str] = None
    contains_text: Optional[str] = None
    limit: int = 1000


@dataclass
class LogStats:
    """Log statistics."""
    total_entries: int
    time_range: Tuple[datetime, datetime]
    level_breakdown: Dict[str, int]
    event_breakdown: Dict[str, int]
    service_breakdown: Dict[str, int]
    error_count: int
    warning_count: int
    avg_processing_time_ms: float


class LogAggregator:
    """Aggregate and analyze structured JSON logs."""
    
    def __init__(self, log_file: str, logger: StructuredLogger):
        self.log_file = Path(log_file)
        self.logger = logger
        
        # Ensure log directory exists
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
    
    def query_logs(self, query: LogQuery) -> List[Dict[str, Any]]:
        """Query logs with filters."""
        matching_logs = []
        
        try:
            for log_entry in self._read_log_entries():
                if self._matches_query(log_entry, query):
                    matching_logs.append(log_entry)
                    
                    if len(matching_logs) >= query.limit:
                        break
                        
        except Exception as e:
            self.logger.log_error(
                "log_query_error",
                str(e),
                {"query": query.__dict__, "log_file": str(self.log_file)}
            )
        
        return matching_logs
    
    def _read_log_entries(self) -> Iterator[Dict[str, Any]]:
        """Read log entries from file."""
        if not self.log_file.exists():
            return
        
        # Handle both regular and gzipped log files
        if self.log_file.suffix == '.gz':
            file_opener = gzip.open
        else:
            file_opener = open
        
        try:
            with file_opener(self.log_file, 'rt', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        log_entry = json.loads(line)
                        log_entry['_line_number'] = line_num
                        yield log_entry
                    except json.JSONDecodeError as e:
                        # Skip malformed lines but log the issue
                        self.logger.logger.warning(f"Malformed JSON at line {line_num}: {e}")
                        continue
                        
        except Exception as e:
            self.logger.log_error(
                "log_file_read_error",
                str(e),
                {"log_file": str(self.log_file)}
            )
    
    def _matches_query(self, log_entry: Dict[str, Any], query: LogQuery) -> bool:
        """Check if log entry matches query criteria."""
        # Time range filter
        if query.start_time or query.end_time:
            timestamp_str = log_entry.get('timestamp')
            if timestamp_str:
                try:
                    timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                    if query.start_time and timestamp < query.start_time:
                        return False
                    if query.end_time and timestamp > query.end_time:
                        return False
                except ValueError:
                    pass
        
        # Level filter
        if query.level and log_entry.get('level') != query.level.upper():
            return False
        
        # Event type filter
        if query.event_type and log_entry.get('event') != query.event_type:
            return False
        
        # Service filter
        if query.service and log_entry.get('service') != query.service:
            return False
        
        # Request ID filter
        if query.request_id and log_entry.get('request_id') != query.request_id:
            return False
        
        # Workflow filter
        if query.workflow and log_entry.get('workflow') != query.workflow:
            return False
        
        # Text search filter
        if query.contains_text:
            log_text = json.dumps(log_entry).lower()
            if query.contains_text.lower() not in log_text:
                return False
        
        return True
    
    def get_log_stats(self, hours: int = 24) -> LogStats:
        """Get log statistics for the specified time period."""
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)
        
        query = LogQuery(start_time=start_time, end_time=end_time, limit=100000)
        logs = self.query_logs(query)
        
        if not logs:
            return LogStats(
                total_entries=0,
                time_range=(start_time, end_time),
                level_breakdown={},
                event_breakdown={},
                service_breakdown={},
                error_count=0,
                warning_count=0,
                avg_processing_time_ms=0.0
            )
        
        # Calculate statistics
        level_counts = Counter()
        event_counts = Counter()
        service_counts = Counter()
        processing_times = []
        
        earliest_time = end_time
        latest_time = start_time
        
        for log in logs:
            # Level breakdown
            level = log.get('level', 'UNKNOWN')
            level_counts[level] += 1
            
            # Event breakdown
            event = log.get('event', 'unknown')
            event_counts[event] += 1
            
            # Service breakdown
            service = log.get('service')
            if service:
                service_counts[service] += 1
            
            # Processing time
            duration = log.get('duration_ms')
            if duration and isinstance(duration, (int, float)):
                processing_times.append(duration)
            
            # Time range
            timestamp_str = log.get('timestamp')
            if timestamp_str:
                try:
                    timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                    earliest_time = min(earliest_time, timestamp)
                    latest_time = max(latest_time, timestamp)
                except ValueError:
                    pass
        
        return LogStats(
            total_entries=len(logs),
            time_range=(earliest_time, latest_time),
            level_breakdown=dict(level_counts),
            event_breakdown=dict(event_counts),
            service_breakdown=dict(service_counts),
            error_count=level_counts.get('ERROR', 0),
            warning_count=level_counts.get('WARNING', 0),
            avg_processing_time_ms=sum(processing_times) / len(processing_times) if processing_times else 0.0
        )
    
    def aggregate_costs_by_request(self, request_id: str) -> Dict[str, Any]:
        """Aggregate all costs for a specific request."""
        query = LogQuery(request_id=request_id, event_type="api_call")
        cost_logs = self.query_logs(query)
        
        total_cost = 0.0
        service_costs = defaultdict(float)
        operations = []
        
        for log in cost_logs:
            cost = log.get('cost_usd', 0.0)
            service = log.get('service', 'unknown')
            operation = log.get('operation', 'unknown')
            
            total_cost += cost
            service_costs[service] += cost
            operations.append({
                'service': service,
                'operation': operation,
                'cost_usd': cost,
                'timestamp': log.get('timestamp')
            })
        
        return {
            'request_id': request_id,
            'total_cost_usd': total_cost,
            'service_breakdown': dict(service_costs),
            'operations': operations,
            'operation_count': len(operations)
        }
    
    def find_expensive_requests(self, hours: int = 24, min_cost: float = 0.10, limit: int = 20) -> List[Dict[str, Any]]:
        """Find requests that exceeded cost thresholds."""
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)
        
        query = LogQuery(
            start_time=start_time,
            end_time=end_time,
            event_type="request_cost_summary",
            limit=10000
        )
        
        cost_summaries = self.query_logs(query)
        expensive_requests = []
        
        for log in cost_summaries:
            total_cost = log.get('total_cost_usd', 0.0)
            if total_cost >= min_cost:
                expensive_requests.append({
                    'request_id': log.get('request_id'),
                    'total_cost_usd': total_cost,
                    'service_breakdown': log.get('service_breakdown', {}),
                    'operation_count': log.get('operation_count', 0),
                    'timestamp': log.get('timestamp')
                })
        
        # Sort by cost descending
        expensive_requests.sort(key=lambda x: x['total_cost_usd'], reverse=True)
        return expensive_requests[:limit]
    
    def analyze_error_patterns(self, hours: int = 24) -> Dict[str, Any]:
        """Analyze error patterns and frequencies."""
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)
        
        query = LogQuery(
            start_time=start_time,
            end_time=end_time,
            level="ERROR",
            limit=10000
        )
        
        error_logs = self.query_logs(query)
        
        error_types = Counter()
        error_services = Counter()
        error_workflows = Counter()
        hourly_errors = defaultdict(int)
        
        for log in error_logs:
            # Error type analysis
            error_type = log.get('error_type', 'unknown')
            error_types[error_type] += 1
            
            # Service analysis
            service = log.get('service')
            if service:
                error_services[service] += 1
            
            # Workflow analysis
            workflow = log.get('workflow')
            if workflow:
                error_workflows[workflow] += 1
            
            # Hourly distribution
            timestamp_str = log.get('timestamp')
            if timestamp_str:
                try:
                    timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                    hour_key = timestamp.replace(minute=0, second=0, microsecond=0)
                    hourly_errors[hour_key.isoformat()] += 1
                except ValueError:
                    pass
        
        return {
            'total_errors': len(error_logs),
            'error_types': dict(error_types.most_common(10)),
            'error_services': dict(error_services.most_common(10)),
            'error_workflows': dict(error_workflows.most_common(10)),
            'hourly_distribution': dict(hourly_errors),
            'analysis_period_hours': hours
        }
    
    def get_workflow_performance(self, workflow_name: str, hours: int = 24) -> Dict[str, Any]:
        """Analyze performance for a specific workflow."""
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)
        
        query = LogQuery(
            start_time=start_time,
            end_time=end_time,
            workflow=workflow_name,
            limit=10000
        )
        
        workflow_logs = self.query_logs(query)
        
        # Filter for workflow step logs
        step_logs = [log for log in workflow_logs if log.get('event') == 'workflow_step']
        
        if not step_logs:
            return {
                'workflow_name': workflow_name,
                'executions': 0,
                'avg_duration_ms': 0.0,
                'step_performance': {},
                'error_rate': 0.0
            }
        
        # Analyze step performance
        step_durations = defaultdict(list)
        step_errors = defaultdict(int)
        
        for log in step_logs:
            step = log.get('step', 'unknown')
            duration = log.get('duration_ms')
            
            if duration and isinstance(duration, (int, float)):
                step_durations[step].append(duration)
            
            # Check for errors in step output
            output_data = log.get('output', {})
            if isinstance(output_data, dict) and output_data.get('error'):
                step_errors[step] += 1
        
        # Calculate step statistics
        step_performance = {}
        for step, durations in step_durations.items():
            step_performance[step] = {
                'avg_duration_ms': sum(durations) / len(durations),
                'min_duration_ms': min(durations),
                'max_duration_ms': max(durations),
                'execution_count': len(durations),
                'error_count': step_errors.get(step, 0),
                'error_rate': step_errors.get(step, 0) / len(durations) if durations else 0
            }
        
        # Overall workflow statistics
        all_durations = [d for durations in step_durations.values() for d in durations]
        total_errors = sum(step_errors.values())
        
        return {
            'workflow_name': workflow_name,
            'executions': len(set(log.get('request_id', '') for log in step_logs)),
            'total_steps': len(step_logs),
            'avg_duration_ms': sum(all_durations) / len(all_durations) if all_durations else 0,
            'step_performance': step_performance,
            'total_errors': total_errors,
            'error_rate': total_errors / len(step_logs) if step_logs else 0,
            'analysis_period_hours': hours
        }
    
    def export_logs_json(self, query: LogQuery, output_file: Optional[str] = None) -> str:
        """Export filtered logs as JSON."""
        logs = self.query_logs(query)
        
        export_data = {
            'query': query.__dict__,
            'total_results': len(logs),
            'exported_at': datetime.utcnow().isoformat(),
            'logs': logs
        }
        
        json_output = json.dumps(export_data, indent=2)
        
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(json_output)
            
            self.logger.logger.info(f"Exported {len(logs)} log entries to {output_file}")
        
        return json_output
    
    def rotate_logs(self, max_size_mb: int = 100, keep_files: int = 5):
        """Rotate log files when they get too large."""
        if not self.log_file.exists():
            return
        
        file_size_mb = self.log_file.stat().st_size / (1024 * 1024)
        
        if file_size_mb > max_size_mb:
            # Create rotated filename with timestamp
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            rotated_name = f"{self.log_file.stem}_{timestamp}.gz"
            rotated_path = self.log_file.parent / rotated_name
            
            # Compress and move current log
            with open(self.log_file, 'rb') as f_in:
                with gzip.open(rotated_path, 'wb') as f_out:
                    f_out.writelines(f_in)
            
            # Remove original file
            self.log_file.unlink()
            
            # Clean up old rotated files
            self._cleanup_old_logs(keep_files)
            
            self.logger.logger.info(f"Rotated log file: {rotated_path}")
    
    def _cleanup_old_logs(self, keep_files: int):
        """Remove old rotated log files."""
        log_pattern = f"{self.log_file.stem}_*.gz"
        rotated_files = list(self.log_file.parent.glob(log_pattern))
        
        if len(rotated_files) > keep_files:
            # Sort by modification time and remove oldest
            rotated_files.sort(key=lambda x: x.stat().st_mtime)
            for old_file in rotated_files[:-keep_files]:
                old_file.unlink()
                self.logger.logger.info(f"Removed old log file: {old_file}")


def create_log_aggregator(log_file: str, logger: StructuredLogger) -> LogAggregator:
    """Factory function to create log aggregator."""
    return LogAggregator(log_file, logger)
