"""
Advanced prompt management system with hot-reload, versioning, and A/B testing.

This module provides comprehensive prompt management capabilities including:
- Hot-reloadable prompt templates
- Version control and rollback
- A/B testing framework
- Performance tracking
- Validation and quality assurance
"""

import asyncio
import json
import yaml
from pathlib import Path
from typing import Dict, Any, Optional, List, Union, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from jinja2 import Template, Environment, FileSystemLoader, TemplateError
import hashlib
import time
from collections import defaultdict
from enum import Enum

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from utils.logging_config import get_logger, StructuredLogger
from utils.cost_tracker import CostTracker


class PromptStatus(Enum):
    """Prompt status enumeration."""
    ACTIVE = "active"
    TESTING = "testing"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


@dataclass
class PromptVersion:
    """Represents a single version of a prompt template."""
    version: str
    content: Dict[str, Any]
    created_at: datetime
    status: PromptStatus = PromptStatus.ACTIVE
    metadata: Dict[str, Any] = field(default_factory=dict)
    performance_metrics: Dict[str, float] = field(default_factory=dict)
    usage_count: int = 0
    success_rate: float = 0.0
    avg_cost: float = 0.0
    avg_latency: float = 0.0


@dataclass
class ABTestConfig:
    """Configuration for A/B testing prompts."""
    test_id: str
    prompt_a: str  # version identifier
    prompt_b: str  # version identifier
    traffic_split: float = 0.5  # 0.0 to 1.0, percentage for variant A
    start_time: datetime = field(default_factory=datetime.utcnow)
    end_time: Optional[datetime] = None
    min_samples: int = 100
    significance_level: float = 0.05
    metrics_to_track: List[str] = field(default_factory=lambda: ["success_rate", "cost", "latency"])
    is_active: bool = True


@dataclass
class PromptUsageMetrics:
    """Metrics for prompt usage tracking."""
    prompt_name: str
    version: str
    timestamp: datetime
    success: bool
    cost_usd: float
    latency_ms: float
    input_tokens: int
    output_tokens: int
    user_feedback: Optional[float] = None  # 0-1 quality score
    error_type: Optional[str] = None
    request_id: str = ""


class PromptManager:
    """
    Advanced prompt management system with hot-reload and A/B testing.
    
    Features:
    - Hot-reloadable YAML templates
    - Version control with rollback capability
    - A/B testing framework
    - Performance tracking and analytics
    - Validation and quality assurance
    - Caching for performance
    """

    def __init__(
        self,
        prompts_dir: Path,
        logger: Optional[StructuredLogger] = None,
        cost_tracker: Optional[CostTracker] = None,
        enable_hot_reload: bool = True,
        cache_size: int = 128
    ):
        self.prompts_dir = Path(prompts_dir)
        self.logger = logger or get_logger(__name__)
        self.cost_tracker = cost_tracker
        self.enable_hot_reload = enable_hot_reload
        
        # Storage for prompts and versions
        self.prompts: Dict[str, Dict[str, PromptVersion]] = defaultdict(dict)
        self.file_mtimes: Dict[str, float] = {}
        self.ab_tests: Dict[str, ABTestConfig] = {}
        self.usage_metrics: List[PromptUsageMetrics] = []
        
        # Jinja2 environment for template rendering
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(self.prompts_dir)),
            autoescape=False
        )
        
        # Performance optimization
        self._cache_size = cache_size
        self._rendered_cache: Dict[str, Tuple[str, float]] = {}  # hash -> (rendered, timestamp)
        
        # Initialize
        self._load_all_prompts()
        self._load_ab_tests()
        
        if enable_hot_reload:
            self._start_file_watcher()

    def _load_all_prompts(self) -> None:
        """Load all prompt templates from the prompts directory."""
        if not self.prompts_dir.exists():
            self.logger.log_error(
                error_type="prompts_directory_not_found",
                error_message=f"Prompts directory not found: {self.prompts_dir}",
                context={"prompts_dir": str(self.prompts_dir)}
            )
            return

        for prompt_file in self.prompts_dir.glob("*.yaml"):
            try:
                self._load_prompt_file(prompt_file)
            except Exception as e:
                self.logger.log_error(
                    error_type="prompt_load_error",
                    error_message=f"Failed to load prompt: {prompt_file.name}",
                    context={"file": str(prompt_file), "error": str(e)}
                )

    def _load_prompt_file(self, prompt_file: Path) -> None:
        """Load a single prompt file and its versions."""
        prompt_name = prompt_file.stem
        
        try:
            with open(prompt_file, 'r', encoding='utf-8') as f:
                prompt_data = yaml.safe_load(f)
            
            # Validate required fields
            if not self._validate_prompt_structure(prompt_data, prompt_name):
                return
            
            version = prompt_data.get("version", "1.0")
            
            # Create prompt version
            prompt_version = PromptVersion(
                version=version,
                content=prompt_data,
                created_at=datetime.utcnow(),
                status=PromptStatus.ACTIVE,
                metadata={
                    "file_path": str(prompt_file),
                    "file_size": prompt_file.stat().st_size,
                    "last_modified": datetime.fromtimestamp(prompt_file.stat().st_mtime)
                }
            )
            
            # Store prompt version
            self.prompts[prompt_name][version] = prompt_version
            self.file_mtimes[str(prompt_file)] = prompt_file.stat().st_mtime
            
            self.logger.log_workflow_step(
                workflow="prompt_management",
                step="prompt_loaded",
                input_data={"prompt_name": prompt_name, "version": version},
                output_data={"loaded": True, "file": str(prompt_file)},
                duration_ms=0
            )
            
        except Exception as e:
            self.logger.log_error(
                error_type="prompt_parse_error",
                error_message=f"Failed to parse prompt file: {prompt_file.name}",
                context={"file": str(prompt_file), "error": str(e)}
            )

    def _validate_prompt_structure(self, prompt_data: Dict[str, Any], prompt_name: str) -> bool:
        """Validate the structure of a prompt template."""
        required_fields = ["version"]
        optional_fields = ["system", "user", "assistant", "variables", "examples", "response_schema"]
        
        # Check required fields
        for field in required_fields:
            if field not in prompt_data:
                self.logger.log_error(
                    error_type="prompt_validation_error",
                    error_message=f"Missing required field '{field}' in prompt {prompt_name}",
                    context={"prompt_name": prompt_name, "missing_field": field}
                )
                return False
        
        # Check that at least one prompt template exists
        has_template = any(field in prompt_data for field in ["system", "user", "assistant"])
        if not has_template:
            self.logger.log_error(
                error_type="prompt_validation_error",
                error_message=f"No prompt templates found in {prompt_name}",
                context={"prompt_name": prompt_name}
            )
            return False
        
        # Validate variables if present
        if "variables" in prompt_data:
            if not isinstance(prompt_data["variables"], list):
                self.logger.log_error(
                    error_type="prompt_validation_error",
                    error_message=f"Variables must be a list in prompt {prompt_name}",
                    context={"prompt_name": prompt_name}
                )
                return False
        
        return True

    def _start_file_watcher(self) -> None:
        """Start background task to watch for file changes."""
        async def watch_files():
            while True:
                try:
                    await asyncio.sleep(1.0)  # Check every second
                    self._check_file_changes()
                except Exception as e:
                    self.logger.log_error(
                        error_type="file_watcher_error",
                        error_message="Error in file watcher",
                        context={"error": str(e)}
                    )
        
        # Start the watcher task
        asyncio.create_task(watch_files())

    def _check_file_changes(self) -> None:
        """Check for changes in prompt files and reload if necessary."""
        for prompt_file in self.prompts_dir.glob("*.yaml"):
            file_path = str(prompt_file)
            current_mtime = prompt_file.stat().st_mtime
            
            if file_path not in self.file_mtimes or self.file_mtimes[file_path] < current_mtime:
                self.logger.log_workflow_step(
                    workflow="prompt_management",
                    step="hot_reload_detected",
                    input_data={"file": file_path},
                    output_data={"reloading": True},
                    duration_ms=0
                )
                
                # Clear cache for this prompt
                prompt_name = prompt_file.stem
                self._clear_cache_for_prompt(prompt_name)
                
                # Reload the prompt
                self._load_prompt_file(prompt_file)

    def _clear_cache_for_prompt(self, prompt_name: str) -> None:
        """Clear cached rendered templates for a specific prompt."""
        keys_to_remove = [
            key for key in self._rendered_cache.keys()
            if key.startswith(f"{prompt_name}:")
        ]
        for key in keys_to_remove:
            del self._rendered_cache[key]

    def get_prompt(
        self,
        name: str,
        version: str = "latest",
        variables: Optional[Dict[str, Any]] = None,
        ab_test_id: Optional[str] = None,
        request_id: str = ""
    ) -> Dict[str, str]:
        """
        Get a rendered prompt template.
        
        Args:
            name: Prompt name
            version: Version identifier or "latest"
            variables: Variables for template rendering
            ab_test_id: A/B test identifier
            request_id: Request ID for tracking
            
        Returns:
            Dictionary with rendered prompt sections
        """
        try:
            # Handle A/B testing
            if ab_test_id and ab_test_id in self.ab_tests:
                version = self._select_ab_variant(ab_test_id, request_id)
            
            # Get prompt version
            prompt_version = self._get_prompt_version(name, version)
            if not prompt_version:
                raise ValueError(f"Prompt '{name}' version '{version}' not found")
            
            # Generate cache key
            cache_key = self._generate_cache_key(name, version, variables)
            
            # Check cache
            if cache_key in self._rendered_cache:
                cached_result, timestamp = self._rendered_cache[cache_key]
                # Cache valid for 5 minutes
                if time.time() - timestamp < 300:
                    return json.loads(cached_result)
            
            # Render the prompt
            rendered_prompt = self._render_prompt(prompt_version, variables or {})
            
            # Cache the result
            self._rendered_cache[cache_key] = (json.dumps(rendered_prompt), time.time())
            
            # Clean cache if too large
            if len(self._rendered_cache) > self._cache_size:
                self._clean_cache()
            
            return rendered_prompt
            
        except Exception as e:
            self.logger.log_error(
                error_type="prompt_get_error",
                error_message=f"Failed to get prompt {name}:{version}",
                context={
                    "prompt_name": name,
                    "version": version,
                    "variables": variables,
                    "error": str(e)
                }
            )
            raise

    def _get_prompt_version(self, name: str, version: str) -> Optional[PromptVersion]:
        """Get a specific version of a prompt."""
        if name not in self.prompts:
            return None
        
        if version == "latest":
            # Get the latest version (highest version number)
            versions = list(self.prompts[name].keys())
            if not versions:
                return None
            
            # Sort versions and get the latest
            latest_version = sorted(versions, key=lambda v: tuple(map(int, v.split('.'))))[-1]
            return self.prompts[name][latest_version]
        
        return self.prompts[name].get(version)

    def _render_prompt(
        self,
        prompt_version: PromptVersion,
        variables: Dict[str, Any]
    ) -> Dict[str, str]:
        """Render a prompt template with variables."""
        result = {}
        content = prompt_version.content
        
        # Get default variables
        default_vars = {}
        if "variables" in content:
            for var_def in content["variables"]:
                if "default" in var_def:
                    default_vars[var_def["name"]] = var_def["default"]
        
        # Merge variables (provided variables override defaults)
        render_vars = {**default_vars, **variables}
        
        # Render each section
        for section in ["system", "user", "assistant"]:
            if section in content:
                try:
                    template = Template(content[section])
                    result[section] = template.render(**render_vars)
                except TemplateError as e:
                    self.logger.log_error(
                        error_type="template_render_error",
                        error_message=f"Failed to render {section} template",
                        context={
                            "prompt_version": prompt_version.version,
                            "section": section,
                            "error": str(e)
                        }
                    )
                    # Return raw template on error
                    result[section] = content[section]
        
        # Add metadata
        result["_metadata"] = {
            "version": prompt_version.version,
            "rendered_at": datetime.utcnow().isoformat(),
            "variables_used": list(render_vars.keys())
        }
        
        return result

    def _generate_cache_key(
        self,
        name: str,
        version: str,
        variables: Optional[Dict[str, Any]]
    ) -> str:
        """Generate a cache key for rendered prompts."""
        key_data = f"{name}:{version}:{json.dumps(variables or {}, sort_keys=True)}"
        return hashlib.md5(key_data.encode()).hexdigest()

    def _clean_cache(self) -> None:
        """Clean old entries from the cache."""
        current_time = time.time()
        keys_to_remove = []
        
        for key, (_, timestamp) in self._rendered_cache.items():
            if current_time - timestamp > 300:  # 5 minutes
                keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self._rendered_cache[key]

    def create_ab_test(
        self,
        test_id: str,
        prompt_name: str,
        version_a: str,
        version_b: str,
        traffic_split: float = 0.5,
        duration_hours: int = 24,
        min_samples: int = 100
    ) -> bool:
        """
        Create a new A/B test for prompt versions.
        
        Args:
            test_id: Unique identifier for the test
            prompt_name: Name of the prompt to test
            version_a: First version to test
            version_b: Second version to test
            traffic_split: Percentage of traffic for version A (0.0-1.0)
            duration_hours: Test duration in hours
            min_samples: Minimum samples before declaring significance
            
        Returns:
            True if test was created successfully
        """
        try:
            # Validate versions exist
            if not self._get_prompt_version(prompt_name, version_a):
                raise ValueError(f"Version {version_a} not found for prompt {prompt_name}")
            
            if not self._get_prompt_version(prompt_name, version_b):
                raise ValueError(f"Version {version_b} not found for prompt {prompt_name}")
            
            # Create test configuration
            ab_test = ABTestConfig(
                test_id=test_id,
                prompt_a=version_a,
                prompt_b=version_b,
                traffic_split=traffic_split,
                start_time=datetime.utcnow(),
                end_time=datetime.utcnow() + timedelta(hours=duration_hours),
                min_samples=min_samples
            )
            
            self.ab_tests[test_id] = ab_test
            
            self.logger.log_workflow_step(
                workflow="prompt_management",
                step="ab_test_created",
                input_data={
                    "test_id": test_id,
                    "prompt_name": prompt_name,
                    "version_a": version_a,
                    "version_b": version_b
                },
                output_data={"created": True},
                duration_ms=0
            )
            
            return True
            
        except Exception as e:
            self.logger.log_error(
                error_type="ab_test_creation_error",
                error_message=f"Failed to create A/B test {test_id}",
                context={"test_id": test_id, "error": str(e)}
            )
            return False

    def _select_ab_variant(self, test_id: str, request_id: str) -> str:
        """Select which variant to use for A/B testing."""
        ab_test = self.ab_tests[test_id]
        
        # Check if test is still active
        if not ab_test.is_active or (ab_test.end_time and datetime.utcnow() > ab_test.end_time):
            # Default to variant A if test is inactive
            return ab_test.prompt_a
        
        # Use request_id hash for consistent assignment
        hash_value = int(hashlib.md5(request_id.encode()).hexdigest(), 16)
        normalized_hash = (hash_value % 10000) / 10000.0
        
        if normalized_hash < ab_test.traffic_split:
            return ab_test.prompt_a
        else:
            return ab_test.prompt_b

    def track_usage(
        self,
        prompt_name: str,
        version: str,
        success: bool,
        cost_usd: float,
        latency_ms: float,
        input_tokens: int,
        output_tokens: int,
        request_id: str = "",
        user_feedback: Optional[float] = None,
        error_type: Optional[str] = None
    ) -> None:
        """Track usage metrics for a prompt."""
        metrics = PromptUsageMetrics(
            prompt_name=prompt_name,
            version=version,
            timestamp=datetime.utcnow(),
            success=success,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            request_id=request_id,
            user_feedback=user_feedback,
            error_type=error_type
        )
        
        self.usage_metrics.append(metrics)
        
        # Update prompt version metrics
        prompt_version = self._get_prompt_version(prompt_name, version)
        if prompt_version:
            prompt_version.usage_count += 1
            
            # Update rolling averages
            total_usage = prompt_version.usage_count
            if success:
                prompt_version.success_rate = (
                    (prompt_version.success_rate * (total_usage - 1) + 1.0) / total_usage
                )
            else:
                prompt_version.success_rate = (
                    prompt_version.success_rate * (total_usage - 1) / total_usage
                )
            
            prompt_version.avg_cost = (
                (prompt_version.avg_cost * (total_usage - 1) + cost_usd) / total_usage
            )
            
            prompt_version.avg_latency = (
                (prompt_version.avg_latency * (total_usage - 1) + latency_ms) / total_usage
            )

    def get_prompt_analytics(
        self,
        prompt_name: str,
        version: Optional[str] = None,
        days: int = 7
    ) -> Dict[str, Any]:
        """Get analytics for a prompt."""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        # Filter metrics
        filtered_metrics = [
            m for m in self.usage_metrics
            if m.prompt_name == prompt_name
            and (version is None or m.version == version)
            and m.timestamp >= cutoff_date
        ]
        
        if not filtered_metrics:
            return {"error": "No metrics found"}
        
        # Calculate statistics
        total_requests = len(filtered_metrics)
        successful_requests = sum(1 for m in filtered_metrics if m.success)
        success_rate = successful_requests / total_requests if total_requests > 0 else 0
        
        total_cost = sum(m.cost_usd for m in filtered_metrics)
        avg_cost = total_cost / total_requests if total_requests > 0 else 0
        
        latencies = [m.latency_ms for m in filtered_metrics]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
        
        return {
            "prompt_name": prompt_name,
            "version": version,
            "period_days": days,
            "total_requests": total_requests,
            "successful_requests": successful_requests,
            "success_rate": success_rate,
            "total_cost_usd": total_cost,
            "avg_cost_usd": avg_cost,
            "avg_latency_ms": avg_latency,
            "error_breakdown": self._get_error_breakdown(filtered_metrics)
        }

    def _get_error_breakdown(self, metrics: List[PromptUsageMetrics]) -> Dict[str, int]:
        """Get breakdown of errors from metrics."""
        error_counts = defaultdict(int)
        for metric in metrics:
            if not metric.success and metric.error_type:
                error_counts[metric.error_type] += 1
        return dict(error_counts)

    def _load_ab_tests(self) -> None:
        """Load A/B test configurations from file."""
        ab_test_file = self.prompts_dir / "ab_tests.yaml"
        if ab_test_file.exists():
            try:
                with open(ab_test_file, 'r') as f:
                    ab_tests_data = yaml.safe_load(f) or {}
                
                for test_id, test_config in ab_tests_data.items():
                    ab_test = ABTestConfig(
                        test_id=test_id,
                        prompt_a=test_config["prompt_a"],
                        prompt_b=test_config["prompt_b"],
                        traffic_split=test_config.get("traffic_split", 0.5),
                        start_time=datetime.fromisoformat(test_config["start_time"]),
                        end_time=datetime.fromisoformat(test_config["end_time"]) if test_config.get("end_time") else None,
                        min_samples=test_config.get("min_samples", 100),
                        is_active=test_config.get("is_active", True)
                    )
                    self.ab_tests[test_id] = ab_test
                    
            except Exception as e:
                self.logger.log_error(
                    error_type="ab_test_load_error",
                    error_message="Failed to load A/B tests configuration",
                    context={"error": str(e)}
                )

    def save_ab_tests(self) -> None:
        """Save A/B test configurations to file."""
        ab_test_file = self.prompts_dir / "ab_tests.yaml"
        
        try:
            ab_tests_data = {}
            for test_id, ab_test in self.ab_tests.items():
                ab_tests_data[test_id] = {
                    "prompt_a": ab_test.prompt_a,
                    "prompt_b": ab_test.prompt_b,
                    "traffic_split": ab_test.traffic_split,
                    "start_time": ab_test.start_time.isoformat(),
                    "end_time": ab_test.end_time.isoformat() if ab_test.end_time else None,
                    "min_samples": ab_test.min_samples,
                    "is_active": ab_test.is_active
                }
            
            with open(ab_test_file, 'w') as f:
                yaml.dump(ab_tests_data, f, default_flow_style=False)
                
        except Exception as e:
            self.logger.log_error(
                error_type="ab_test_save_error",
                error_message="Failed to save A/B tests configuration",
                context={"error": str(e)}
            )

    def list_prompts(self) -> Dict[str, Any]:
        """List all available prompts and their versions."""
        result = {}
        
        for prompt_name, versions in self.prompts.items():
            result[prompt_name] = {
                "versions": list(versions.keys()),
                "latest_version": max(versions.keys(), key=lambda v: tuple(map(int, v.split('.')))),
                "total_usage": sum(v.usage_count for v in versions.values()),
                "avg_success_rate": sum(v.success_rate for v in versions.values()) / len(versions),
                "status": [v.status.value for v in versions.values()]
            }
        
        return result

    def rollback_prompt(self, prompt_name: str, target_version: str) -> bool:
        """Rollback a prompt to a previous version."""
        try:
            prompt_version = self._get_prompt_version(prompt_name, target_version)
            if not prompt_version:
                return False
            
            # Mark as active
            prompt_version.status = PromptStatus.ACTIVE
            
            # Mark other versions as deprecated
            for version, pv in self.prompts[prompt_name].items():
                if version != target_version:
                    pv.status = PromptStatus.DEPRECATED
            
            self.logger.log_workflow_step(
                workflow="prompt_management",
                step="prompt_rollback",
                input_data={"prompt_name": prompt_name, "target_version": target_version},
                output_data={"success": True},
                duration_ms=0
            )
            
            return True
            
        except Exception as e:
            self.logger.log_error(
                error_type="prompt_rollback_error",
                error_message=f"Failed to rollback prompt {prompt_name} to {target_version}",
                context={"prompt_name": prompt_name, "target_version": target_version, "error": str(e)}
            )
            return False


# Global prompt manager instance
prompt_manager: Optional[PromptManager] = None


def initialize_prompt_manager(
    prompts_dir: Path,
    logger: Optional[StructuredLogger] = None,
    cost_tracker: Optional[CostTracker] = None,
    enable_hot_reload: bool = True
) -> PromptManager:
    """Initialize the global prompt manager."""
    global prompt_manager
    prompt_manager = PromptManager(
        prompts_dir=prompts_dir,
        logger=logger,
        cost_tracker=cost_tracker,
        enable_hot_reload=enable_hot_reload
    )
    return prompt_manager


def get_prompt_manager() -> Optional[PromptManager]:
    """Get the global prompt manager instance."""
    return prompt_manager
