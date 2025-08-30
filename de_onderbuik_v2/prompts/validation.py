"""
Prompt Validation and Quality Assurance System.

This module provides comprehensive validation and quality assurance for prompt templates,
including structural validation, content quality checks, and performance validation.
"""

import re
import json
import yaml
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import jsonschema
from jinja2 import Template, TemplateSyntaxError, Environment
import statistics

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from utils.logging_config import get_logger, StructuredLogger


class ValidationLevel(Enum):
    """Validation severity levels."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ValidationCategory(Enum):
    """Categories of validation checks."""
    STRUCTURE = "structure"
    CONTENT = "content"
    TEMPLATE = "template"
    SCHEMA = "schema"
    PERFORMANCE = "performance"
    SECURITY = "security"
    ACCESSIBILITY = "accessibility"


@dataclass
class ValidationIssue:
    """Represents a validation issue found in a prompt."""
    category: ValidationCategory
    level: ValidationLevel
    code: str
    message: str
    location: Optional[str] = None
    suggestion: Optional[str] = None
    context: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category.value,
            "level": self.level.value,
            "code": self.code,
            "message": self.message,
            "location": self.location,
            "suggestion": self.suggestion,
            "context": self.context
        }


@dataclass
class ValidationResult:
    """Results of prompt validation."""
    prompt_name: str
    version: str
    is_valid: bool
    issues: List[ValidationIssue] = field(default_factory=list)
    quality_score: float = 0.0
    performance_metrics: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def critical_issues(self) -> List[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == ValidationLevel.CRITICAL]
    
    @property
    def error_issues(self) -> List[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == ValidationLevel.ERROR]
    
    @property
    def warning_issues(self) -> List[ValidationIssue]:
        return [issue for issue in self.issues if issue.level == ValidationLevel.WARNING]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "prompt_name": self.prompt_name,
            "version": self.version,
            "is_valid": self.is_valid,
            "quality_score": self.quality_score,
            "issue_summary": {
                "critical": len(self.critical_issues),
                "errors": len(self.error_issues),
                "warnings": len(self.warning_issues),
                "total": len(self.issues)
            },
            "issues": [issue.to_dict() for issue in self.issues],
            "performance_metrics": self.performance_metrics
        }


class PromptValidator:
    """
    Comprehensive prompt validation and quality assurance system.
    
    Features:
    - Structural validation (YAML format, required fields)
    - Template syntax validation (Jinja2)
    - Content quality checks (readability, clarity)
    - Schema validation (response schemas)
    - Performance validation (token usage, complexity)
    - Security checks (injection prevention)
    - Accessibility validation (language support)
    """
    
    def __init__(
        self,
        logger: Optional[StructuredLogger] = None,
        strict_mode: bool = False
    ):
        self.logger = logger or get_logger(__name__)
        self.strict_mode = strict_mode
        
        # Load validation rules
        self.validation_rules = self._load_validation_rules()
        
        # Initialize Jinja2 environment for template testing
        self.jinja_env = Environment()
        
        # Quality thresholds
        self.quality_thresholds = {
            "min_quality_score": 0.7,
            "max_template_complexity": 50,
            "max_prompt_length": 5000,
            "max_variables": 20,
            "min_examples": 1
        }
    
    def validate_prompt(
        self,
        prompt_data: Dict[str, Any],
        prompt_name: str,
        version: str = "1.0"
    ) -> ValidationResult:
        """
        Validate a prompt template comprehensively.
        
        Args:
            prompt_data: The prompt template data
            prompt_name: Name of the prompt
            version: Version of the prompt
            
        Returns:
            ValidationResult with all issues and quality metrics
        """
        result = ValidationResult(
            prompt_name=prompt_name,
            version=version,
            is_valid=True
        )
        
        # Run all validation checks
        self._validate_structure(prompt_data, result)
        self._validate_content(prompt_data, result)
        self._validate_templates(prompt_data, result)
        self._validate_schema(prompt_data, result)
        self._validate_performance(prompt_data, result)
        self._validate_security(prompt_data, result)
        self._validate_accessibility(prompt_data, result)
        
        # Calculate overall quality score
        result.quality_score = self._calculate_quality_score(result)
        
        # Determine if prompt is valid
        result.is_valid = (
            len(result.critical_issues) == 0 and
            len(result.error_issues) == 0 and
            result.quality_score >= self.quality_thresholds["min_quality_score"]
        )
        
        self.logger.log_workflow_step(
            workflow="prompt_validation",
            step="validation_completed",
            input_data={
                "prompt_name": prompt_name,
                "version": version,
                "validation_checks": 7
            },
            output_data={
                "is_valid": result.is_valid,
                "quality_score": result.quality_score,
                "total_issues": len(result.issues)
            },
            duration_ms=0
        )
        
        return result
    
    def _validate_structure(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate the structural integrity of the prompt."""
        
        # Check required fields
        required_fields = ["version", "description"]
        for field in required_fields:
            if field not in prompt_data:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.ERROR,
                    code="MISSING_REQUIRED_FIELD",
                    message=f"Missing required field: {field}",
                    location=f"root.{field}",
                    suggestion=f"Add the required field '{field}' to the prompt template"
                ))
        
        # Check version format
        if "version" in prompt_data:
            version = prompt_data["version"]
            if not isinstance(version, str) or not re.match(r'^\d+\.\d+(\.\d+)?$', version):
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.ERROR,
                    code="INVALID_VERSION_FORMAT",
                    message=f"Invalid version format: {version}",
                    location="root.version",
                    suggestion="Use semantic versioning format (e.g., '1.0', '1.2.3')"
                ))
        
        # Check for at least one prompt template
        template_fields = ["system", "user", "assistant"]
        has_template = any(field in prompt_data for field in template_fields)
        if not has_template:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.STRUCTURE,
                level=ValidationLevel.CRITICAL,
                code="NO_PROMPT_TEMPLATES",
                message="No prompt templates found",
                location="root",
                suggestion="Add at least one of: system, user, or assistant template"
            ))
        
        # Validate variables structure
        if "variables" in prompt_data:
            variables = prompt_data["variables"]
            if not isinstance(variables, list):
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.ERROR,
                    code="INVALID_VARIABLES_TYPE",
                    message="Variables must be a list",
                    location="root.variables",
                    suggestion="Convert variables to a list of variable definitions"
                ))
            else:
                self._validate_variables(variables, result)
        
        # Validate examples structure
        if "examples" in prompt_data:
            examples = prompt_data["examples"]
            if not isinstance(examples, list):
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.WARNING,
                    code="INVALID_EXAMPLES_TYPE",
                    message="Examples should be a list",
                    location="root.examples",
                    suggestion="Convert examples to a list of input/output pairs"
                ))
    
    def _validate_variables(self, variables: List[Dict[str, Any]], result: ValidationResult) -> None:
        """Validate variable definitions."""
        for i, var in enumerate(variables):
            if not isinstance(var, dict):
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.ERROR,
                    code="INVALID_VARIABLE_TYPE",
                    message=f"Variable {i} must be a dictionary",
                    location=f"root.variables[{i}]"
                ))
                continue
            
            # Check required variable fields
            if "name" not in var:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.ERROR,
                    code="MISSING_VARIABLE_NAME",
                    message=f"Variable {i} missing 'name' field",
                    location=f"root.variables[{i}].name"
                ))
            
            # Check variable name format
            if "name" in var and not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', var["name"]):
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.STRUCTURE,
                    level=ValidationLevel.ERROR,
                    code="INVALID_VARIABLE_NAME",
                    message=f"Invalid variable name: {var['name']}",
                    location=f"root.variables[{i}].name",
                    suggestion="Use only letters, numbers, and underscores; start with letter or underscore"
                ))
    
    def _validate_content(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate content quality and clarity."""
        
        # Check description quality
        if "description" in prompt_data:
            description = prompt_data["description"]
            if len(description) < 10:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.CONTENT,
                    level=ValidationLevel.WARNING,
                    code="SHORT_DESCRIPTION",
                    message="Description is very short",
                    location="root.description",
                    suggestion="Provide a more detailed description of the prompt's purpose"
                ))
        
        # Check prompt template lengths
        for template_type in ["system", "user", "assistant"]:
            if template_type in prompt_data:
                template = prompt_data[template_type]
                if isinstance(template, str):
                    length = len(template)
                    
                    if length > self.quality_thresholds["max_prompt_length"]:
                        result.issues.append(ValidationIssue(
                            category=ValidationCategory.CONTENT,
                            level=ValidationLevel.WARNING,
                            code="LONG_PROMPT_TEMPLATE",
                            message=f"{template_type} template is very long ({length} chars)",
                            location=f"root.{template_type}",
                            suggestion="Consider breaking down into smaller, focused prompts"
                        ))
                    
                    # Check for clarity issues
                    self._check_content_clarity(template, template_type, result)
        
        # Check examples quality
        if "examples" in prompt_data:
            examples = prompt_data["examples"]
            if isinstance(examples, list) and len(examples) < self.quality_thresholds["min_examples"]:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.CONTENT,
                    level=ValidationLevel.WARNING,
                    code="FEW_EXAMPLES",
                    message="Very few examples provided",
                    location="root.examples",
                    suggestion="Add more examples to improve prompt performance"
                ))
    
    def _check_content_clarity(self, content: str, location: str, result: ValidationResult) -> None:
        """Check content for clarity and readability issues."""
        
        # Check for excessive capitalization
        caps_ratio = sum(1 for c in content if c.isupper()) / len(content) if content else 0
        if caps_ratio > 0.3:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.CONTENT,
                level=ValidationLevel.WARNING,
                code="EXCESSIVE_CAPITALIZATION",
                message="Excessive use of capital letters",
                location=f"root.{location}",
                suggestion="Use normal capitalization for better readability"
            ))
        
        # Check for very long sentences
        sentences = re.split(r'[.!?]+', content)
        long_sentences = [s for s in sentences if len(s.split()) > 30]
        if long_sentences:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.CONTENT,
                level=ValidationLevel.INFO,
                code="LONG_SENTENCES",
                message=f"Found {len(long_sentences)} very long sentences",
                location=f"root.{location}",
                suggestion="Break down long sentences for better clarity",
                context={"long_sentence_count": len(long_sentences)}
            ))
        
        # Check for unclear pronouns
        unclear_pronouns = re.findall(r'\b(it|this|that|they|them)\b', content.lower())
        if len(unclear_pronouns) > 5:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.CONTENT,
                level=ValidationLevel.INFO,
                code="UNCLEAR_PRONOUNS",
                message="Many unclear pronouns found",
                location=f"root.{location}",
                suggestion="Replace pronouns with specific nouns for clarity"
            ))
    
    def _validate_templates(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate Jinja2 template syntax and structure."""
        
        for template_type in ["system", "user", "assistant"]:
            if template_type not in prompt_data:
                continue
            
            template_content = prompt_data[template_type]
            if not isinstance(template_content, str):
                continue
            
            try:
                # Parse template
                template = self.jinja_env.from_string(template_content)
                
                # Check template complexity
                complexity = self._calculate_template_complexity(template_content)
                if complexity > self.quality_thresholds["max_template_complexity"]:
                    result.issues.append(ValidationIssue(
                        category=ValidationCategory.TEMPLATE,
                        level=ValidationLevel.WARNING,
                        code="COMPLEX_TEMPLATE",
                        message=f"{template_type} template is very complex (score: {complexity})",
                        location=f"root.{template_type}",
                        suggestion="Simplify template logic or break into smaller templates"
                    ))
                
                # Check for undefined variables
                undefined_vars = self._find_undefined_variables(template_content, prompt_data)
                for var in undefined_vars:
                    result.issues.append(ValidationIssue(
                        category=ValidationCategory.TEMPLATE,
                        level=ValidationLevel.ERROR,
                        code="UNDEFINED_VARIABLE",
                        message=f"Undefined variable: {var}",
                        location=f"root.{template_type}",
                        suggestion=f"Define variable '{var}' in the variables section"
                    ))
                
            except TemplateSyntaxError as e:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.TEMPLATE,
                    level=ValidationLevel.CRITICAL,
                    code="TEMPLATE_SYNTAX_ERROR",
                    message=f"Template syntax error: {str(e)}",
                    location=f"root.{template_type}",
                    suggestion="Fix the Jinja2 template syntax error"
                ))
    
    def _calculate_template_complexity(self, template: str) -> int:
        """Calculate template complexity score."""
        complexity = 0
        
        # Count control structures
        complexity += len(re.findall(r'{%\s*(if|for|while)', template)) * 3
        complexity += len(re.findall(r'{%\s*(else|elif)', template)) * 2
        complexity += len(re.findall(r'{%\s*endif', template)) * 1
        
        # Count variables
        complexity += len(re.findall(r'{{.*?}}', template)) * 1
        
        # Count filters
        complexity += len(re.findall(r'\|', template)) * 1
        
        # Count nested structures
        nesting_depth = 0
        max_nesting = 0
        for char in template:
            if char == '{':
                nesting_depth += 1
                max_nesting = max(max_nesting, nesting_depth)
            elif char == '}':
                nesting_depth = max(0, nesting_depth - 1)
        
        complexity += max_nesting * 2
        
        return complexity
    
    def _find_undefined_variables(
        self,
        template_content: str,
        prompt_data: Dict[str, Any]
    ) -> Set[str]:
        """Find variables used in template but not defined."""
        # Extract variables from template
        template_vars = set(re.findall(r'{{\s*([a-zA-Z_][a-zA-Z0-9_\.]*)', template_content))
        template_vars.update(re.findall(r'{%\s*(?:if|for)\s+[^%]*?([a-zA-Z_][a-zA-Z0-9_\.]*)', template_content))
        
        # Get defined variables
        defined_vars = set()
        if "variables" in prompt_data and isinstance(prompt_data["variables"], list):
            for var_def in prompt_data["variables"]:
                if isinstance(var_def, dict) and "name" in var_def:
                    defined_vars.add(var_def["name"])
        
        # Add common built-in variables
        defined_vars.update(["loop", "item", "index", "length"])
        
        # Find undefined variables (ignore dotted access)
        undefined = set()
        for var in template_vars:
            base_var = var.split('.')[0]
            if base_var not in defined_vars:
                undefined.add(base_var)
        
        return undefined
    
    def _validate_schema(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate response schema definitions."""
        
        if "response_schema" not in prompt_data:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.SCHEMA,
                level=ValidationLevel.WARNING,
                code="MISSING_RESPONSE_SCHEMA",
                message="No response schema defined",
                location="root.response_schema",
                suggestion="Add a response schema to validate LLM outputs"
            ))
            return
        
        schema = prompt_data["response_schema"]
        
        try:
            # Validate schema is valid JSON Schema
            jsonschema.Draft7Validator.check_schema(schema)
            
            # Check schema completeness
            if "type" not in schema:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.SCHEMA,
                    level=ValidationLevel.WARNING,
                    code="MISSING_SCHEMA_TYPE",
                    message="Response schema missing 'type' field",
                    location="root.response_schema.type",
                    suggestion="Add 'type' field to response schema"
                ))
            
            # Check for required fields in object schemas
            if schema.get("type") == "object" and "required" not in schema:
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.SCHEMA,
                    level=ValidationLevel.INFO,
                    code="NO_REQUIRED_FIELDS",
                    message="Object schema has no required fields",
                    location="root.response_schema.required",
                    suggestion="Consider specifying required fields for better validation"
                ))
            
        except jsonschema.SchemaError as e:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.SCHEMA,
                level=ValidationLevel.ERROR,
                code="INVALID_JSON_SCHEMA",
                message=f"Invalid JSON Schema: {str(e)}",
                location="root.response_schema",
                suggestion="Fix JSON Schema validation errors"
            ))
    
    def _validate_performance(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate performance-related aspects."""
        
        # Estimate token usage
        total_tokens = 0
        for template_type in ["system", "user", "assistant"]:
            if template_type in prompt_data and isinstance(prompt_data[template_type], str):
                # Rough token estimation (1 token ≈ 4 characters)
                total_tokens += len(prompt_data[template_type]) // 4
        
        result.performance_metrics["estimated_tokens"] = total_tokens
        
        if total_tokens > 2000:  # High token usage
            result.issues.append(ValidationIssue(
                category=ValidationCategory.PERFORMANCE,
                level=ValidationLevel.WARNING,
                code="HIGH_TOKEN_USAGE",
                message=f"High estimated token usage: {total_tokens}",
                location="root",
                suggestion="Consider reducing prompt length to lower API costs",
                context={"estimated_tokens": total_tokens}
            ))
        
        # Check variable count
        var_count = 0
        if "variables" in prompt_data and isinstance(prompt_data["variables"], list):
            var_count = len(prompt_data["variables"])
        
        result.performance_metrics["variable_count"] = var_count
        
        if var_count > self.quality_thresholds["max_variables"]:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.PERFORMANCE,
                level=ValidationLevel.WARNING,
                code="TOO_MANY_VARIABLES",
                message=f"Many variables defined: {var_count}",
                location="root.variables",
                suggestion="Consider reducing variable count for simpler templates"
            ))
    
    def _validate_security(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate security aspects of the prompt."""
        
        # Check for potential injection patterns
        injection_patterns = [
            (r'{{.*?\|.*?safe.*?}}', "UNSAFE_FILTER", "Using 'safe' filter can lead to injection"),
            (r'exec\s*\(', "EXEC_USAGE", "Using exec() function is dangerous"),
            (r'eval\s*\(', "EVAL_USAGE", "Using eval() function is dangerous"),
            (r'import\s+os', "OS_IMPORT", "Importing os module in templates is risky"),
        ]
        
        for template_type in ["system", "user", "assistant"]:
            if template_type not in prompt_data:
                continue
            
            template_content = prompt_data[template_type]
            if not isinstance(template_content, str):
                continue
            
            for pattern, code, message in injection_patterns:
                if re.search(pattern, template_content, re.IGNORECASE):
                    result.issues.append(ValidationIssue(
                        category=ValidationCategory.SECURITY,
                        level=ValidationLevel.ERROR,
                        code=code,
                        message=message,
                        location=f"root.{template_type}",
                        suggestion="Remove or replace with safer alternatives"
                    ))
        
        # Check for hardcoded secrets
        secret_patterns = [
            (r'api[_-]?key["\s]*[:=]["\s]*[a-zA-Z0-9]+', "HARDCODED_API_KEY"),
            (r'password["\s]*[:=]["\s]*[a-zA-Z0-9]+', "HARDCODED_PASSWORD"),
            (r'secret["\s]*[:=]["\s]*[a-zA-Z0-9]+', "HARDCODED_SECRET"),
        ]
        
        full_content = json.dumps(prompt_data)
        for pattern, code in secret_patterns:
            if re.search(pattern, full_content, re.IGNORECASE):
                result.issues.append(ValidationIssue(
                    category=ValidationCategory.SECURITY,
                    level=ValidationLevel.CRITICAL,
                    code=code,
                    message="Potential hardcoded secret detected",
                    location="root",
                    suggestion="Use environment variables or secure configuration"
                ))
    
    def _validate_accessibility(self, prompt_data: Dict[str, Any], result: ValidationResult) -> None:
        """Validate accessibility and internationalization aspects."""
        
        # Check for localization support
        if "localization" not in prompt_data:
            result.issues.append(ValidationIssue(
                category=ValidationCategory.ACCESSIBILITY,
                level=ValidationLevel.INFO,
                code="NO_LOCALIZATION",
                message="No localization support defined",
                location="root.localization",
                suggestion="Consider adding localization for multiple languages"
            ))
        
        # Check for language-specific content
        for template_type in ["system", "user", "assistant"]:
            if template_type not in prompt_data:
                continue
            
            template_content = prompt_data[template_type]
            if not isinstance(template_content, str):
                continue
            
            # Check for English-only assumptions
            english_indicators = ["please", "you", "your", "the", "and", "or"]
            if any(word in template_content.lower() for word in english_indicators):
                # Check if there's language handling
                if "language" not in str(prompt_data.get("variables", [])):
                    result.issues.append(ValidationIssue(
                        category=ValidationCategory.ACCESSIBILITY,
                        level=ValidationLevel.INFO,
                        code="ENGLISH_ONLY_CONTENT",
                        message="Template appears to be English-only",
                        location=f"root.{template_type}",
                        suggestion="Consider adding language variable and localization"
                    ))
                break
    
    def _calculate_quality_score(self, result: ValidationResult) -> float:
        """Calculate overall quality score for the prompt."""
        base_score = 1.0
        
        # Deduct for issues
        for issue in result.issues:
            if issue.level == ValidationLevel.CRITICAL:
                base_score -= 0.3
            elif issue.level == ValidationLevel.ERROR:
                base_score -= 0.2
            elif issue.level == ValidationLevel.WARNING:
                base_score -= 0.1
            elif issue.level == ValidationLevel.INFO:
                base_score -= 0.05
        
        # Bonus for good practices
        if result.performance_metrics.get("variable_count", 0) > 0:
            base_score += 0.05  # Has variables
        
        if result.performance_metrics.get("estimated_tokens", 0) < 1000:
            base_score += 0.05  # Reasonable token usage
        
        return max(0.0, min(1.0, base_score))
    
    def _load_validation_rules(self) -> Dict[str, Any]:
        """Load validation rules configuration."""
        # This would typically load from a configuration file
        return {
            "required_fields": ["version", "description"],
            "optional_fields": ["system", "user", "assistant", "variables", "examples"],
            "max_template_length": 5000,
            "max_variables": 20,
            "min_examples": 1
        }
    
    def validate_batch(
        self,
        prompts: Dict[str, Dict[str, Any]]
    ) -> Dict[str, ValidationResult]:
        """Validate multiple prompts at once."""
        results = {}
        
        for prompt_name, prompt_data in prompts.items():
            version = prompt_data.get("version", "1.0")
            results[prompt_name] = self.validate_prompt(prompt_data, prompt_name, version)
        
        return results
    
    def generate_report(
        self,
        results: Dict[str, ValidationResult],
        format: str = "json"
    ) -> str:
        """Generate a validation report."""
        
        # Summary statistics
        total_prompts = len(results)
        valid_prompts = sum(1 for r in results.values() if r.is_valid)
        avg_quality = statistics.mean(r.quality_score for r in results.values()) if results else 0
        
        total_issues = sum(len(r.issues) for r in results.values())
        critical_issues = sum(len(r.critical_issues) for r in results.values())
        
        report_data = {
            "summary": {
                "total_prompts": total_prompts,
                "valid_prompts": valid_prompts,
                "invalid_prompts": total_prompts - valid_prompts,
                "average_quality_score": round(avg_quality, 3),
                "total_issues": total_issues,
                "critical_issues": critical_issues
            },
            "results": {
                name: result.to_dict()
                for name, result in results.items()
            }
        }
        
        if format == "json":
            return json.dumps(report_data, indent=2)
        elif format == "yaml":
            return yaml.dump(report_data, default_flow_style=False)
        else:
            return str(report_data)


# Global validator instance
prompt_validator: Optional[PromptValidator] = None


def initialize_prompt_validator(
    logger: Optional[StructuredLogger] = None,
    strict_mode: bool = False
) -> PromptValidator:
    """Initialize the global prompt validator."""
    global prompt_validator
    prompt_validator = PromptValidator(
        logger=logger,
        strict_mode=strict_mode
    )
    return prompt_validator


def get_prompt_validator() -> Optional[PromptValidator]:
    """Get the global prompt validator instance."""
    return prompt_validator
