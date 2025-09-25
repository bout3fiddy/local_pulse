#!/usr/bin/env python3
"""
Entity Enrichment Comparison Script - Tavily vs Google Custom Search

Purpose:
    Comprehensive comparison tool that extracts entities from poster analysis outputs
    and performs parallel enrichment using both Tavily and Google Custom Search APIs.
    Provides detailed comparison analysis to evaluate enrichment quality and coverage.

Critical Components:
    - Entity extraction from poster analysis JSON outputs
    - Parallel enrichment using Tavily and Google Custom Search
    - Comprehensive comparison analysis and reporting
    - Rich terminal output with detailed statistics
    - JSON export for further analysis

Navigation Guide:
    1. Start with main() function for CLI interface
    2. EntityEnrichmentComparator class handles all comparison logic
    3. extract_entities_from_output() parses poster analysis files
    4. enrich_with_tavily() and enrich_with_google() perform searches
    5. compare_enrichment_results() analyzes differences

Design Decisions:
    - Functional approach with clear separation of concerns
    - Parallel processing for efficient API utilization
    - Comprehensive error handling and logging
    - Rich terminal output for human readability
    - Structured JSON output for programmatic analysis
    - Cost tracking integration for budget management

Dependencies:
    - Used by: Manual analysis workflows, enrichment evaluation
    - Depends on: TavilyExtractor, GoogleCustomSearchExtractor, rich, json
    - External: Tavily API, Google Custom Search API

Example Usage:
    # Compare enrichment for specific output file
    python scripts/entity_enrichment_comparison.py outputs/analysis.json
    
    # Compare multiple files
    python scripts/entity_enrichment_comparison.py outputs/*.json
    
    # JSON output only
    python scripts/entity_enrichment_comparison.py --json outputs/analysis.json

Performance Notes:
    - Processing time: ~2-10 seconds per entity (depending on API response times)
    - Memory usage: ~10-50MB depending on result sizes
    - API costs: Varies by plan (Tavily: $0.005-0.008/search, Google: Free/Paid tiers)
"""

import asyncio
import json
import logging
import os
import sys
import time
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field

# Add the project root to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

from de_onderbuik.extractors.tavily_extractor import TavilyExtractor, TavilyAPIError
from de_onderbuik.extractors.google_custom_search_extractor import (
    GoogleCustomSearchExtractor, 
    GoogleCustomSearchAPIError
)
from de_onderbuik.utils.cost_calculator import get_global_cost_tracker, format_cost_summary
from de_onderbuik.utils.rich_utils import (
    setup_rich_logging, 
    get_console, 
    print_panel, 
    print_error,
    print_success
)

# Configure logging
logger = logging.getLogger(__name__)


@dataclass
class EntityInfo:
    """Represents an extracted entity with metadata."""
    name: str
    entity_type: str
    confidence: float
    insights: str = ""
    is_musical: bool = False
    social_media: Dict[str, str] = field(default_factory=dict)
    description: str = ""
    source_file: str = ""


@dataclass
class EnrichmentResult:
    """Represents enrichment results from a search provider."""
    provider: str
    entity: EntityInfo
    query: str
    success: bool
    response_time: float
    cost: float
    results_count: int
    unique_domains: int
    total_content_length: int
    error_message: Optional[str] = None
    raw_results: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ComparisonResult:
    """Represents comparison between Tavily and Google Custom Search results."""
    entity: EntityInfo
    tavily_result: Optional[EnrichmentResult]
    google_result: Optional[EnrichmentResult]
    
    # Comparison metrics
    common_domains: Set[str] = field(default_factory=set)
    unique_tavily_domains: Set[str] = field(default_factory=set)
    unique_google_domains: Set[str] = field(default_factory=set)
    
    tavily_advantage_score: float = 0.0
    google_advantage_score: float = 0.0
    
    # Content comparison
    content_overlap_ratio: float = 0.0
    unique_insights: Dict[str, List[str]] = field(default_factory=dict)


class EntityEnrichmentComparator:
    """
    Main class for comparing entity enrichment between Tavily and Google Custom Search.
    
    Handles entity extraction, parallel enrichment, and comprehensive comparison analysis.
    """
    
    def __init__(self):
        """Initialize the comparator with API clients."""
        self.cost_tracker = get_global_cost_tracker()
        
        try:
            self.tavily_extractor = TavilyExtractor()
            logger.info("Tavily extractor initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Tavily extractor: {e}")
            self.tavily_extractor = None
        
        try:
            self.google_extractor = GoogleCustomSearchExtractor()
            logger.info("Google Custom Search extractor initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Google Custom Search extractor: {e}")
            self.google_extractor = None
        
        if not self.tavily_extractor and not self.google_extractor:
            raise RuntimeError("Failed to initialize any search extractors. Check your API configuration.")
    
    def extract_entities_from_output(self, output_file: str) -> List[EntityInfo]:
        """
        Extract entities from poster analysis output JSON file.
        
        @param output_file: Path to poster analysis output JSON file
        @type output_file: str
        @return: List of extracted entities
        @rtype: List[EntityInfo]
        @raises: ValueError if file cannot be parsed
        """
        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            entities = []
            
            # Extract entities from the analysis output
            if "entities" in data:
                for entity_data in data["entities"]:
                    entity = EntityInfo(
                        name=entity_data.get("name", ""),
                        entity_type=entity_data.get("entity_type", "Unknown"),
                        confidence=entity_data.get("confidence", 0.0),
                        insights=entity_data.get("insights", ""),
                        is_musical=entity_data.get("is_musical", False),
                        social_media=entity_data.get("social_media", {}),
                        description=entity_data.get("description", ""),
                        source_file=output_file
                    )
                    entities.append(entity)
            
            logger.info(f"Extracted {len(entities)} entities from {output_file}")
            return entities
            
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in file {output_file}: {e}") from e
        except FileNotFoundError:
            raise ValueError(f"Output file not found: {output_file}")
        except Exception as e:
            raise ValueError(f"Failed to extract entities from {output_file}: {e}") from e
    
    def enrich_with_tavily(self, entity: EntityInfo) -> Optional[EnrichmentResult]:
        """
        Enrich entity using Tavily search.
        
        @param entity: Entity to enrich
        @type entity: EntityInfo
        @return: Enrichment result or None if failed
        @rtype: Optional[EnrichmentResult]
        """
        if not self.tavily_extractor:
            logger.warning("Tavily extractor not available")
            return None
        
        # Create search query based on entity type and information
        query = self._create_search_query(entity)
        
        try:
            start_time = time.time()
            
            # Perform comprehensive Tavily search
            results = self.tavily_extractor.extract_maximum_information(
                query=query,
                max_results=10,
                search_depth="advanced"
            )
            
            response_time = time.time() - start_time
            
            # Extract metrics
            stats = results.get("consolidated_data", {}).get("statistics", {})
            results_count = stats.get("unique_urls", 0)
            unique_domains = stats.get("unique_domains", 0)
            total_content_length = stats.get("total_content_length", 0)
            
            # Estimate cost (this should be tracked by the extractor)
            cost = 0.008  # Rough estimate for advanced search
            
            return EnrichmentResult(
                provider="Tavily",
                entity=entity,
                query=query,
                success=True,
                response_time=response_time,
                cost=cost,
                results_count=results_count,
                unique_domains=unique_domains,
                total_content_length=total_content_length,
                raw_results=results
            )
            
        except TavilyAPIError as e:
            logger.error(f"Tavily search failed for entity '{entity.name}': {e}")
            return EnrichmentResult(
                provider="Tavily",
                entity=entity,
                query=query,
                success=False,
                response_time=0.0,
                cost=0.0,
                results_count=0,
                unique_domains=0,
                total_content_length=0,
                error_message=str(e)
            )
        except Exception as e:
            logger.exception(f"Unexpected error in Tavily search for '{entity.name}': {e}")
            return None
    
    def enrich_with_google(self, entity: EntityInfo) -> Optional[EnrichmentResult]:
        """
        Enrich entity using Google Custom Search.
        
        @param entity: Entity to enrich
        @type entity: EntityInfo
        @return: Enrichment result or None if failed
        @rtype: Optional[EnrichmentResult]
        """
        if not self.google_extractor:
            logger.warning("Google Custom Search extractor not available")
            return None
        
        # Create search query based on entity type and information
        query = self._create_search_query(entity)
        
        try:
            start_time = time.time()
            
            # Perform Google Custom Search
            results = self.google_extractor.search(
                query=query,
                num_results=10
            )
            
            response_time = time.time() - start_time
            
            # Extract metrics
            stats = results.get("statistics", {})
            results_count = stats.get("results_returned", 0)
            unique_domains = stats.get("unique_domains", 0)
            
            # Calculate content length from snippets
            total_content_length = sum(
                len(item.get("snippet", "")) for item in results.get("items", [])
            )
            
            # Calculate actual cost using the cost tracker
            try:
                cost = self.cost_tracker.calculate_google_cse_cost(
                    queries=1,
                    daily_usage=0  # In production, track daily usage
                )
            except Exception as e:
                logger.warning(f"Failed to calculate Google CSE cost: {e}")
                cost = 0.0
            
            return EnrichmentResult(
                provider="Google Custom Search",
                entity=entity,
                query=query,
                success=True,
                response_time=response_time,
                cost=cost,
                results_count=results_count,
                unique_domains=unique_domains,
                total_content_length=total_content_length,
                raw_results=results
            )
            
        except GoogleCustomSearchAPIError as e:
            logger.error(f"Google Custom Search failed for entity '{entity.name}': {e}")
            return EnrichmentResult(
                provider="Google Custom Search",
                entity=entity,
                query=query,
                success=False,
                response_time=0.0,
                cost=0.0,
                results_count=0,
                unique_domains=0,
                total_content_length=0,
                error_message=str(e)
            )
        except Exception as e:
            logger.exception(f"Unexpected error in Google Custom Search for '{entity.name}': {e}")
            return None
    
    def _create_search_query(self, entity: EntityInfo) -> str:
        """
        Create optimized search query based on entity information.
        
        @param entity: Entity to create query for
        @type entity: EntityInfo
        @return: Optimized search query
        @rtype: str
        """
        # Base query with entity name
        query_parts = [entity.name]
        
        # Add entity type context
        if entity.entity_type.lower() == "artist":
            if entity.is_musical:
                query_parts.extend(["musician", "artist", "music"])
            else:
                query_parts.extend(["artist", "illustrator", "designer"])
        elif entity.entity_type.lower() == "venue":
            query_parts.extend(["venue", "location", "events"])
        elif entity.entity_type.lower() == "event":
            query_parts.extend(["event", "concert", "show"])
        
        # Add location context if available in insights
        insights_lower = entity.insights.lower()
        if "utrecht" in insights_lower:
            query_parts.append("Utrecht")
        elif "amsterdam" in insights_lower:
            query_parts.append("Amsterdam")
        elif "netherlands" in insights_lower or "dutch" in insights_lower:
            query_parts.append("Netherlands")
        
        return " ".join(query_parts)
    
    def compare_enrichment_results(
        self, 
        tavily_result: Optional[EnrichmentResult], 
        google_result: Optional[EnrichmentResult]
    ) -> ComparisonResult:
        """
        Compare enrichment results from Tavily and Google Custom Search.
        
        @param tavily_result: Tavily enrichment result
        @type tavily_result: Optional[EnrichmentResult]
        @param google_result: Google Custom Search enrichment result
        @type google_result: Optional[EnrichmentResult]
        @return: Comparison analysis
        @rtype: ComparisonResult
        """
        # Determine the entity (prefer tavily, fallback to google)
        entity = (tavily_result.entity if tavily_result else 
                 google_result.entity if google_result else 
                 None)
        
        if not entity:
            raise ValueError("No valid results to compare")
        
        comparison = ComparisonResult(
            entity=entity,
            tavily_result=tavily_result,
            google_result=google_result
        )
        
        # Extract domains from both results
        tavily_domains = set()
        google_domains = set()
        
        if tavily_result and tavily_result.success:
            consolidated_data = tavily_result.raw_results.get("consolidated_data", {})
            tavily_domains = set(consolidated_data.get("unique_domains", []))
        
        if google_result and google_result.success:
            google_domains = set(google_result.raw_results.get("domains", []))
        
        # Calculate domain overlap
        comparison.common_domains = tavily_domains & google_domains
        comparison.unique_tavily_domains = tavily_domains - google_domains
        comparison.unique_google_domains = google_domains - tavily_domains
        
        # Calculate advantage scores based on multiple factors
        tavily_score = 0.0
        google_score = 0.0
        
        if tavily_result and tavily_result.success:
            tavily_score += min(tavily_result.results_count / 10.0, 1.0) * 0.3  # Results count (max 30%)
            tavily_score += min(tavily_result.unique_domains / 5.0, 1.0) * 0.3   # Domain diversity (max 30%)
            tavily_score += min(tavily_result.total_content_length / 10000.0, 1.0) * 0.4  # Content richness (max 40%)
        
        if google_result and google_result.success:
            google_score += min(google_result.results_count / 10.0, 1.0) * 0.3
            google_score += min(google_result.unique_domains / 5.0, 1.0) * 0.3
            google_score += min(google_result.total_content_length / 5000.0, 1.0) * 0.4  # Lower threshold for snippets
        
        comparison.tavily_advantage_score = tavily_score
        comparison.google_advantage_score = google_score
        
        # Calculate content overlap (simplified)
        if tavily_result and google_result and both_successful(tavily_result, google_result):
            total_domains = len(tavily_domains | google_domains)
            if total_domains > 0:
                comparison.content_overlap_ratio = len(comparison.common_domains) / total_domains
        
        return comparison
    
    def run_comparison(self, output_files: List[str], max_entities_per_file: int = 5) -> Dict[str, Any]:
        """
        Run comprehensive comparison across multiple output files.
        
        @param output_files: List of poster analysis output files
        @type output_files: List[str]
        @param max_entities_per_file: Maximum entities to process per file
        @type max_entities_per_file: int
        @return: Comprehensive comparison results
        @rtype: Dict[str, Any]
        """
        comparison_start_time = time.time()
        
        # Extract all entities
        all_entities = []
        for output_file in output_files:
            try:
                entities = self.extract_entities_from_output(output_file)
                # Limit entities per file to manage API costs
                all_entities.extend(entities[:max_entities_per_file])
            except Exception as e:
                logger.error(f"Failed to process {output_file}: {e}")
                continue
        
        if not all_entities:
            raise ValueError("No entities found in any output files")
        
        logger.info(f"Processing {len(all_entities)} entities from {len(output_files)} files")
        
        # Run enrichment for all entities
        comparisons = []
        total_cost = 0.0
        
        for i, entity in enumerate(all_entities, 1):
            logger.info(f"Processing entity {i}/{len(all_entities)}: {entity.name} ({entity.entity_type})")
            
            # Enrich with both providers
            tavily_result = self.enrich_with_tavily(entity)
            google_result = self.enrich_with_google(entity)
            
            # Track costs
            if tavily_result:
                total_cost += tavily_result.cost
            if google_result:
                total_cost += google_result.cost
            
            # Compare results
            comparison = self.compare_enrichment_results(tavily_result, google_result)
            comparisons.append(comparison)
            
            # Brief pause to be respectful to APIs
            time.sleep(0.5)
        
        total_time = time.time() - comparison_start_time
        
        # Generate summary statistics
        summary = self._generate_comparison_summary(comparisons, total_time, total_cost)
        
        return {
            "summary": summary,
            "comparisons": comparisons,
            "metadata": {
                "total_entities": len(all_entities),
                "total_files": len(output_files),
                "total_time": total_time,
                "total_cost": total_cost,
                "timestamp": datetime.now().isoformat()
            }
        }
    
    def _generate_comparison_summary(
        self, 
        comparisons: List[ComparisonResult], 
        total_time: float, 
        total_cost: float
    ) -> Dict[str, Any]:
        """Generate comprehensive summary statistics."""
        if not comparisons:
            return {"error": "No comparisons to analyze"}
        
        # Success rates
        tavily_successes = sum(1 for c in comparisons if c.tavily_result and c.tavily_result.success)
        google_successes = sum(1 for c in comparisons if c.google_result and c.google_result.success)
        both_successes = sum(1 for c in comparisons if both_successful(c.tavily_result, c.google_result))
        
        # Performance metrics
        avg_tavily_time = np.mean([c.tavily_result.response_time for c in comparisons 
                                  if c.tavily_result and c.tavily_result.success]) if tavily_successes > 0 else 0
        avg_google_time = np.mean([c.google_result.response_time for c in comparisons 
                                  if c.google_result and c.google_result.success]) if google_successes > 0 else 0
        
        # Content metrics
        avg_tavily_results = np.mean([c.tavily_result.results_count for c in comparisons 
                                     if c.tavily_result and c.tavily_result.success]) if tavily_successes > 0 else 0
        avg_google_results = np.mean([c.google_result.results_count for c in comparisons 
                                     if c.google_result and c.google_result.success]) if google_successes > 0 else 0
        
        # Domain diversity
        avg_tavily_domains = np.mean([c.tavily_result.unique_domains for c in comparisons 
                                     if c.tavily_result and c.tavily_result.success]) if tavily_successes > 0 else 0
        avg_google_domains = np.mean([c.google_result.unique_domains for c in comparisons 
                                     if c.google_result and c.google_result.success]) if google_successes > 0 else 0
        
        # Advantage analysis
        tavily_wins = sum(1 for c in comparisons if c.tavily_advantage_score > c.google_advantage_score)
        google_wins = sum(1 for c in comparisons if c.google_advantage_score > c.tavily_advantage_score)
        ties = len(comparisons) - tavily_wins - google_wins
        
        return {
            "success_rates": {
                "tavily_success_rate": tavily_successes / len(comparisons),
                "google_success_rate": google_successes / len(comparisons),
                "both_success_rate": both_successes / len(comparisons)
            },
            "performance": {
                "avg_tavily_response_time": avg_tavily_time,
                "avg_google_response_time": avg_google_time,
                "total_processing_time": total_time,
                "total_cost": total_cost
            },
            "content_metrics": {
                "avg_tavily_results": avg_tavily_results,
                "avg_google_results": avg_google_results,
                "avg_tavily_domains": avg_tavily_domains,
                "avg_google_domains": avg_google_domains
            },
            "advantage_analysis": {
                "tavily_wins": tavily_wins,
                "google_wins": google_wins,
                "ties": ties,
                "tavily_win_rate": tavily_wins / len(comparisons),
                "google_win_rate": google_wins / len(comparisons)
            }
        }


def both_successful(tavily_result: Optional[EnrichmentResult], google_result: Optional[EnrichmentResult]) -> bool:
    """Check if both results were successful."""
    return (tavily_result and tavily_result.success and 
            google_result and google_result.success)


def display_comparison_results(results: Dict[str, Any]) -> None:
    """Display comparison results using rich formatting."""
    console = get_console()
    if not console:
        # Fallback to simple display
        summary = results.get("summary", {})
        print(f"\nEntity Enrichment Comparison Results")
        print(f"Total Entities: {results.get('metadata', {}).get('total_entities', 0)}")
        print(f"Total Time: {results.get('metadata', {}).get('total_time', 0):.2f}s")
        print(f"Total Cost: ${results.get('metadata', {}).get('total_cost', 0):.4f}")
        
        success_rates = summary.get("success_rates", {})
        print(f"\nSuccess Rates:")
        print(f"  Tavily: {success_rates.get('tavily_success_rate', 0):.1%}")
        print(f"  Google: {success_rates.get('google_success_rate', 0):.1%}")
        
        advantage = summary.get("advantage_analysis", {})
        print(f"\nAdvantage Analysis:")
        print(f"  Tavily Wins: {advantage.get('tavily_wins', 0)}")
        print(f"  Google Wins: {advantage.get('google_wins', 0)}")
        print(f"  Ties: {advantage.get('ties', 0)}")
        
        return
    
    # Rich display
    from rich.table import Table
    from rich.panel import Panel
    
    summary = results.get("summary", {})
    metadata = results.get("metadata", {})
    
    # Main summary panel
    summary_text = (
        f"🎯 [bold]Total Entities:[/bold] {metadata.get('total_entities', 0)}\n"
        f"📁 [bold]Files Processed:[/bold] {metadata.get('total_files', 0)}\n"
        f"⚡ [bold]Total Time:[/bold] {metadata.get('total_time', 0):.2f}s\n"
        f"💰 [bold]Total Cost:[/bold] ${metadata.get('total_cost', 0):.4f}\n"
        f"📅 [bold]Timestamp:[/bold] {metadata.get('timestamp', 'N/A')}"
    )
    
    console.print(Panel(summary_text, title="📊 Comparison Summary", border_style="blue"))
    
    # Success rates table
    success_rates = summary.get("success_rates", {})
    success_table = Table(title="✅ Success Rates", show_header=True, header_style="bold green")
    success_table.add_column("Provider", style="cyan")
    success_table.add_column("Success Rate", justify="right")
    success_table.add_column("Description", style="dim")
    
    success_table.add_row(
        "Tavily", 
        f"{success_rates.get('tavily_success_rate', 0):.1%}",
        "Advanced web search with AI analysis"
    )
    success_table.add_row(
        "Google CSE", 
        f"{success_rates.get('google_success_rate', 0):.1%}",
        "Google's custom search engine"
    )
    success_table.add_row(
        "Both Success", 
        f"{success_rates.get('both_success_rate', 0):.1%}",
        "Both providers returned results"
    )
    
    console.print(success_table)
    
    # Performance comparison
    performance = summary.get("performance", {})
    perf_table = Table(title="⚡ Performance Comparison", show_header=True, header_style="bold magenta")
    perf_table.add_column("Metric", style="cyan")
    perf_table.add_column("Tavily", justify="right")
    perf_table.add_column("Google CSE", justify="right")
    
    perf_table.add_row(
        "Avg Response Time",
        f"{performance.get('avg_tavily_response_time', 0):.2f}s",
        f"{performance.get('avg_google_response_time', 0):.2f}s"
    )
    
    # Content metrics
    content = summary.get("content_metrics", {})
    perf_table.add_row(
        "Avg Results Count",
        f"{content.get('avg_tavily_results', 0):.1f}",
        f"{content.get('avg_google_results', 0):.1f}"
    )
    perf_table.add_row(
        "Avg Unique Domains",
        f"{content.get('avg_tavily_domains', 0):.1f}",
        f"{content.get('avg_google_domains', 0):.1f}"
    )
    
    console.print(perf_table)
    
    # Advantage analysis
    advantage = summary.get("advantage_analysis", {})
    advantage_text = (
        f"🏆 [bold green]Tavily Wins:[/bold green] {advantage.get('tavily_wins', 0)} "
        f"({advantage.get('tavily_win_rate', 0):.1%})\n"
        f"🥈 [bold blue]Google Wins:[/bold blue] {advantage.get('google_wins', 0)} "
        f"({advantage.get('google_win_rate', 0):.1%})\n"
        f"🤝 [bold yellow]Ties:[/bold yellow] {advantage.get('ties', 0)}"
    )
    
    console.print(Panel(advantage_text, title="🏁 Advantage Analysis", border_style="green"))


def main():
    """
    Main CLI interface for entity enrichment comparison.
    
    Usage:
        python scripts/entity_enrichment_comparison.py output_file.json
        python scripts/entity_enrichment_comparison.py outputs/*.json
        python scripts/entity_enrichment_comparison.py --json output_file.json
    """
    import argparse
    import glob
    import numpy as np
    
    # Configure logging
    setup_rich_logging()
    
    parser = argparse.ArgumentParser(
        description="Compare entity enrichment between Tavily and Google Custom Search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/entity_enrichment_comparison.py outputs/analysis.json
  python scripts/entity_enrichment_comparison.py outputs/*.json --max-entities 3
  python scripts/entity_enrichment_comparison.py --json outputs/analysis.json
        """
    )
    
    parser.add_argument(
        "files",
        nargs="+",
        help="Poster analysis output JSON files to process"
    )
    
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results in JSON format only"
    )
    
    parser.add_argument(
        "--max-entities",
        type=int,
        default=5,
        help="Maximum entities to process per file (default: 5)"
    )
    
    parser.add_argument(
        "--output",
        help="Save detailed results to JSON file"
    )
    
    args = parser.parse_args()
    
    try:
        # Expand glob patterns
        all_files = []
        for pattern in args.files:
            if "*" in pattern or "?" in pattern:
                all_files.extend(glob.glob(pattern))
            else:
                all_files.append(pattern)
        
        # Remove duplicates and check existence
        unique_files = []
        for file_path in set(all_files):
            if os.path.exists(file_path):
                unique_files.append(file_path)
            else:
                logger.warning(f"File not found: {file_path}")
        
        if not unique_files:
            print_error("No valid output files found")
            sys.exit(1)
        
        if not args.json:
            print_panel(
                f"🔍 [bold blue]Entity Enrichment Comparison[/bold blue]\n"
                f"Comparing Tavily vs Google Custom Search for entity enrichment\n"
                f"Processing {len(unique_files)} files with max {args.max_entities} entities per file",
                title="Welcome to Entity Enrichment Comparison"
            )
        
        # Initialize comparator
        comparator = EntityEnrichmentComparator()
        
        # Run comparison
        results = comparator.run_comparison(unique_files, args.max_entities)
        
        # Output results
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False, default=str))
        else:
            display_comparison_results(results)
            
            # Show cost summary
            cost_summary = comparator.cost_tracker.get_cost_summary()
            cost_text = format_cost_summary(cost_summary)
            print_panel(cost_text, title="💰 Cost Summary", style="yellow")
        
        # Save detailed results if requested
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False, default=str)
            
            if not args.json:
                print_success(f"Detailed results saved to: {args.output}")
        
    except KeyboardInterrupt:
        if not args.json:
            print_error("Comparison cancelled by user")
        sys.exit(0)
    except Exception as e:
        if args.json:
            print(json.dumps({"error": str(e)}, indent=2))
        else:
            print_error(f"Comparison failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
