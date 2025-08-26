#!/usr/bin/env python3
"""
De Onderbuik V2 CLI - Command Line Interface for Local Pulse V2 Architecture
=============================================================================

This script provides a comprehensive command-line interface for the V2 de_onderbuik 
system, offering image processing, conversational queries, and system monitoring.

Features:
- 🖼️ Image processing with poster detection and enrichment
- 💬 Conversational query processing with smart routing  
- 📊 System health checks and metrics
- 🎯 Static and dynamic workflow execution
- 📁 Batch processing capabilities
- 🔄 Real-time progress tracking

Usage:
    # Process a single image
    poetry run python de_onderbuik_cli.py image /path/to/image.jpg
    
    # Process conversational query
    poetry run python de_onderbuik_cli.py query "Find electronic music events in Amsterdam this weekend"
    
    # System health check
    poetry run python de_onderbuik_cli.py health
    
    # Interactive mode
    poetry run python de_onderbuik_cli.py interactive

@version: 1.0.0 (V2 Architecture)
"""

import asyncio
import json
import logging
import os
import sys
import time
import argparse
import warnings
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
import traceback

# Remove warning suppression - we want to fix the real issue

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from de_onderbuik.agent.core.orchestrator import MasterOrchestrator
from de_onderbuik.agent.core.protocols import (
    AgentTask, 
    RequestType, 
    OrchestratorRequest, 
    TaskStatus
)
from de_onderbuik.agent.core.exceptions import AgentError
from de_onderbuik.utils.cost_tracker import cost_tracker


class DeOnderbuikCLI:
    """Command-line interface for the V2 de_onderbuik system."""
    
    def __init__(self):
        """Initialize the CLI with orchestrator."""
        self.orchestrator = None
        self.verbose = False
    
    def _setup_logging(self, verbose: bool = False):
        """
        Set up logging configuration for console output.
        
        Args:
            verbose: Enable debug-level logging
        """
        # Create custom formatter for better readability
        class ColoredFormatter(logging.Formatter):
            """Custom formatter with colors and emojis."""
            
            COLORS = {
                'DEBUG': '\033[36m',    # Cyan
                'INFO': '\033[32m',     # Green  
                'WARNING': '\033[33m',  # Yellow
                'ERROR': '\033[31m',    # Red
                'CRITICAL': '\033[35m', # Magenta
                'RESET': '\033[0m'      # Reset
            }
            
            ICONS = {
                'DEBUG': '🔍',
                'INFO': 'ℹ️ ',
                'WARNING': '⚠️ ',
                'ERROR': '❌',
                'CRITICAL': '🚨'
            }
            
            def __init__(self, verbose_mode=False):
                super().__init__()
                self.verbose_mode = verbose_mode
                
            def format(self, record):
                # Get color and icon for log level
                color = self.COLORS.get(record.levelname, self.COLORS['RESET'])
                icon = self.ICONS.get(record.levelname, '')
                reset = self.COLORS['RESET']
                
                # Format the message
                if self.verbose_mode:
                    # Show detailed info in verbose mode
                    formatted = f"{color}{icon} [{record.name}] {record.getMessage()}{reset}"
                else:
                    # Show simplified info in normal mode
                    formatted = f"{color}{icon} {record.getMessage()}{reset}"
                
                return formatted
        
        # Configure root logger
        logging.root.handlers.clear()
        
        # Create console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(ColoredFormatter(verbose_mode=verbose))
        
        # Set log level based on verbosity
        if verbose:
            logging.root.setLevel(logging.DEBUG)
            console_handler.setLevel(logging.DEBUG)
            # Also show debug messages from our modules
            logging.getLogger('de_onderbuik').setLevel(logging.DEBUG)
        else:
            logging.root.setLevel(logging.INFO)
            console_handler.setLevel(logging.INFO)
            # Show info and above from our modules
            logging.getLogger('de_onderbuik').setLevel(logging.INFO)
        
        # Add handler to root logger
        logging.root.addHandler(console_handler)
        
        # Suppress noisy loggers
        logging.getLogger('aiohttp').setLevel(logging.WARNING)
        logging.getLogger('urllib3').setLevel(logging.WARNING)
        logging.getLogger('google.auth').setLevel(logging.WARNING)
        logging.getLogger('google.cloud').setLevel(logging.WARNING)
    
    async def initialize(self, verbose: bool = False) -> bool:
        """
        Initialize the MasterOrchestrator with all agents.
        
        Args:
            verbose: Enable detailed logging
            
        Returns:
            True if initialization successful
        """
        try:
            self.verbose = verbose
            
            # Configure logging
            self._setup_logging(verbose)
            
            if verbose:
                print("🚀 Initializing De Onderbuik V2 System...")
            
            # Get API keys from environment
            openrouter_key = os.getenv("OPENROUTER_API_KEY")
            replicate_key = os.getenv("REPLICATE_API_KEY")
            tavily_key = os.getenv("TAVILY_API_KEY")
            
            if verbose:
                print(f"🔑 OpenRouter API Key: {'✅ Found' if openrouter_key else '❌ Missing'}")
                print(f"🔑 Replicate API Key: {'✅ Found' if replicate_key else '❌ Missing'}")
                print(f"🔑 Tavily API Key: {'✅ Found' if tavily_key else '❌ Missing'}")
            
            # Initialize orchestrator with project ID for Firestore
            project_id = os.getenv("GCP_PROJECT_ID", "localpulse-469114")
            self.orchestrator = MasterOrchestrator(
                project_id=project_id,
                enable_caching=True,
                openrouter_api_key=openrouter_key
            )
            
            if verbose:
                print("📦 Loading Phase 1 agents...")
            
            # Initialize with all Phase 1 agents
            await self.orchestrator.initialize()
            
            if verbose:
                print("✅ De Onderbuik V2 system ready!")
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to initialize system: {e}")
            if verbose:
                traceback.print_exc()
            return False
    
    async def process_image(self, image_path: str, output_dir: Optional[str] = None) -> Dict[str, Any]:
        """
        Process an image through the V2 pipeline.
        
        Args:
            image_path: Path to the image file
            output_dir: Optional directory to save results
            
        Returns:
            Processing results
        """
        try:
            if not os.path.exists(image_path):
                raise FileNotFoundError(f"Image file not found: {image_path}")
            
            if self.verbose:
                print(f"📸 Processing image: {image_path}")
                print(f"📊 Image size: {os.path.getsize(image_path)} bytes")
            
            # Read and encode image data properly
            import base64
            with open(image_path, 'rb') as f:
                image_data = f.read()
            
            image_b64 = base64.b64encode(image_data).decode('utf-8')
            
            if self.verbose:
                print(f"📝 Image encoded: {len(image_b64)} characters")
            
            # Create orchestrator request for image processing
            request = OrchestratorRequest(
                request_id=f"img_{int(time.time())}",
                request_type=RequestType.IMAGE_PROCESSING,
                source="cli",
                payload={
                    'image_path': image_path,
                    'image_data': image_b64,
                    'user_context': {
                        'output_format': 'detailed',
                        'enable_enrichment': True,
                        'show_raw_data': True
                    }
                }
            )
            
            if self.verbose:
                print("🤖 Running image processing workflow...")
            
            # Process through orchestrator
            response = await self.orchestrator.process_orchestrator_request(request)
            
            if self.verbose:
                print(f"🔍 Response status: {response.get('status')}")
                print(f"📊 Response keys: {list(response.keys())}")
                if response.get('error'):
                    print(f"⚠️ Response error: {response.get('error')}")
            
            # Save results if output directory specified
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
                output_file = os.path.join(
                    output_dir, 
                    f"{Path(image_path).stem}_v2_result.json"
                )
                with open(output_file, 'w') as f:
                    json.dump(response, f, indent=2, default=str)
                
                if self.verbose:
                    print(f"💾 Results saved to: {output_file}")
            
            return response
            
        except Exception as e:
            error_msg = f"Failed to process image: {e}"
            print(f"❌ {error_msg}")
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg, "status": "failed"}
    
    async def process_query(self, query: str) -> Dict[str, Any]:
        """
        Process a conversational query through the V2 pipeline.
        
        Args:
            query: Natural language query
            
        Returns:
            Query processing results
        """
        try:
            if not query.strip():
                raise ValueError("Query cannot be empty")
            
            if self.verbose:
                print(f"💬 Processing query: {query}")
            
            # Create orchestrator request for conversational query
            request = OrchestratorRequest(
                request_id=f"query_{int(time.time())}",
                request_type=RequestType.CONVERSATIONAL_QUERY,
                source="cli",
                payload={
                    'query': query,
                    'user_context': {
                        'detailed_response': True,
                        'enable_enrichment': True
                    }
                }
            )
            
            if self.verbose:
                print("🧠 Analyzing query complexity and routing...")
            
            # Process through orchestrator
            response = await self.orchestrator.process_orchestrator_request(request)
            
            return response
            
        except Exception as e:
            error_msg = f"Failed to process query: {e}"
            print(f"❌ {error_msg}")
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg, "status": "failed"}
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform system health check.
        
        Returns:
            Health check results
        """
        try:
            if self.verbose:
                print("🏥 Performing system health check...")
            
            # Create health check task
            task = AgentTask(
                task_id=f"health_{int(time.time())}",
                capability="health_check",
                payload={}
            )
            
            # Execute health check
            result = await self.orchestrator.execute(task)
            
            if result.status == TaskStatus.SUCCESS:
                health_data = result.result
                
                if self.verbose:
                    print("✅ System Health Check Results:")
                    print(f"   📊 Status: {health_data.get('orchestrator_status', 'unknown')}")
                    print(f"   🤖 Agents: {health_data.get('healthy_agents', 0)}/{health_data.get('registered_agents', 0)}")
                    print(f"   🔌 Circuit Breaker: {health_data.get('circuit_breaker_status', 'unknown')}")
                
                return health_data
            else:
                error_msg = f"Health check failed: {result.error}"
                print(f"❌ {error_msg}")
                return {"error": error_msg, "status": "unhealthy"}
            
        except Exception as e:
            error_msg = f"Health check error: {e}"
            print(f"❌ {error_msg}")
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg, "status": "error"}
    
    async def get_metrics(self) -> Dict[str, Any]:
        """
        Get comprehensive system metrics.
        
        Returns:
            System metrics
        """
        try:
            if self.verbose:
                print("📊 Collecting system metrics...")
            
            # Create metrics task
            task = AgentTask(
                task_id=f"metrics_{int(time.time())}",
                capability="get_metrics",
                payload={}
            )
            
            # Execute metrics collection
            result = await self.orchestrator.execute(task)
            
            if result.status == TaskStatus.SUCCESS:
                metrics = result.result
                
                if self.verbose:
                    print("📈 System Metrics Summary:")
                    orch_metrics = metrics.get('orchestrator_metrics', {})
                    print(f"   🔄 Workflows Executed: {orch_metrics.get('static_workflows_executed', 0)} static, {orch_metrics.get('dynamic_workflows_executed', 0)} dynamic")
                    print(f"   ✅ Success Rate: {orch_metrics.get('success_rate', 0):.1%}")
                    print(f"   ⚡ Avg Response Time: {orch_metrics.get('average_response_time_ms', 0):.1f}ms")
                
                return metrics
            else:
                error_msg = f"Metrics collection failed: {result.error}"
                print(f"❌ {error_msg}")
                return {"error": error_msg}
            
        except Exception as e:
            error_msg = f"Metrics error: {e}"
            print(f"❌ {error_msg}")
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg}
    
    async def interactive_mode(self):
        """Run interactive CLI mode."""
        print("🎯 De Onderbuik V2 Interactive Mode")
        print("Commands: image <path>, query <text>, health, metrics, help, quit")
        print("=" * 60)
        
        while True:
            try:
                user_input = input("\n🤖 de_onderbuik> ").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("👋 Goodbye!")
                    break
                
                elif user_input.lower() == 'help':
                    print("\nAvailable commands:")
                    print("  image <path>     - Process an image file")
                    print("  query <text>     - Process a conversational query")
                    print("  health          - Check system health")
                    print("  metrics         - Show system metrics")
                    print("  help            - Show this help")
                    print("  quit            - Exit interactive mode")
                
                elif user_input.lower() == 'health':
                    await self.health_check()
                
                elif user_input.lower() == 'metrics':
                    await self.get_metrics()
                
                elif user_input.startswith('image '):
                    image_path = user_input[6:].strip()
                    result = await self.process_image(image_path)
                    if result.get('status') != 'failed':
                        print(f"✅ Image processed successfully!")
                        print(f"📊 Status: {result.get('status')}")
                        if result.get('result'):
                            print(f"📝 Results: {len(str(result.get('result')))} characters")
                
                elif user_input.startswith('query '):
                    query = user_input[6:].strip()
                    result = await self.process_query(query)
                    if result.get('status') != 'failed':
                        print(f"✅ Query processed successfully!")
                        print(f"📊 Status: {result.get('status')}")
                        if result.get('result'):
                            print(f"📝 Response available ({len(str(result.get('result')))} characters)")
                
                else:
                    print(f"❓ Unknown command: {user_input}")
                    print("Type 'help' for available commands")
            
            except KeyboardInterrupt:
                print("\n👋 Goodbye!")
                break
            except Exception as e:
                print(f"❌ Error: {e}")
    
    async def cleanup(self):
        """Clean up resources."""
        if self.orchestrator:
            await self.orchestrator.shutdown()
        
        # Force cleanup of any remaining aiohttp sessions
        try:
            import gc
            import aiohttp
            
            # Close any lingering aiohttp sessions
            for obj in gc.get_objects():
                if isinstance(obj, aiohttp.ClientSession):
                    if not obj.closed:
                        await obj.close()
            
            gc.collect()  # Force garbage collection
        except Exception as e:
            print(f"Warning: Error during session cleanup: {e}")


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="De Onderbuik V2 CLI - Local Pulse V2 Architecture",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process an image
  python de_onderbuik_cli.py image images/poster.jpg
  
  # Process a query
  python de_onderbuik_cli.py query "Find techno events in Berlin"
  
  # System health check
  python de_onderbuik_cli.py health
  
  # Interactive mode
  python de_onderbuik_cli.py interactive
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Image processing command
    image_parser = subparsers.add_parser('image', help='Process an image')
    image_parser.add_argument('path', help='Path to image file')
    image_parser.add_argument('--output', '-o', help='Output directory for results')
    
    # Query processing command
    query_parser = subparsers.add_parser('query', help='Process a conversational query')
    query_parser.add_argument('text', help='Query text')
    
    # Health check command
    subparsers.add_parser('health', help='Check system health')
    
    # Metrics command
    subparsers.add_parser('metrics', help='Show system metrics')
    
    # Interactive mode
    subparsers.add_parser('interactive', help='Start interactive mode')
    
    # Global options (must come before subparsers)
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose output')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Initialize CLI
    cli = DeOnderbuikCLI()
    
    try:
        # Initialize system
        success = await cli.initialize(verbose=args.verbose)
        if not success:
            print("❌ Failed to initialize system")
            return 1
        
        # Execute command
        if args.command == 'image':
            result = await cli.process_image(args.path, args.output)
            if result.get('status') == 'failed':
                return 1
            
            # Display the formatted response from the response formatter
            workflow_result = result.get('result') or {}
            # Check for formatted_message in the response sub-object
            response_data = workflow_result.get('response') or {}
            formatted_message = response_data.get('formatted_message') or workflow_result.get('formatted_message')
            
            # Always show completion message, then formatted response
            print("\n" + "="*60)
            print("📋 PROCESSING COMPLETE - FINAL RESULT:")
            print("="*60)
            
            if formatted_message:
                print(formatted_message)
            else:
                # If response formatting failed, try to extract enriched data from the failed workflow
                enriched_event = None
                
                # First try the direct path
                if workflow_result and 'enriched_event' in workflow_result:
                    enriched_event = workflow_result['enriched_event']
                
                # If that fails, try to get it from the result's intermediate steps
                if not enriched_event and result.get('status') == 'failed':
                    # The orchestrator might have partial results from completed steps
                    # Let's check if there's intermediate workflow data
                    if 'workflow_id' in workflow_result:
                        # We can try to find the enrichment step result
                        logger.info(f"Workflow failed, trying to extract enriched data from completed steps")
                    
                    # Try to find enriched event in any nested structure
                    def find_enriched_event(obj, depth=0):
                        if depth > 5:  # Prevent infinite recursion
                            return None
                        if isinstance(obj, dict):
                            if 'enriched_event' in obj:
                                return obj['enriched_event']
                            for value in obj.values():
                                result = find_enriched_event(value, depth + 1)
                                if result:
                                    return result
                        elif isinstance(obj, (list, tuple)):
                            for item in obj:
                                result = find_enriched_event(item, depth + 1)
                                if result:
                                    return result
                        return None
                    
                    enriched_event = find_enriched_event(result)
                
                if enriched_event:
                    print("🎉 **Image Processing Complete!**\n")
                    
                    # Show basic event info
                    event = enriched_event.get('event', {})
                    if event and event.get('name'):
                        print(f"🎪 **Event:** {event.get('name')}")
                        if event.get('description'):
                            print(f"📝 **Description:** {event.get('description')}")
                        print(f"📂 **Category:** {event.get('category', 'music')}")
                        print("")
                    
                    # Show venue
                    venue = enriched_event.get('venue', {})
                    if venue and venue.get('name'):
                        print(f"📍 **Venue:** {venue.get('name')}")
                        location = venue.get('location', {})
                        if location:
                            city = location.get('city', '')
                            country = location.get('country', '')
                            if city or country:
                                print(f"🌍 **Location:** {city}, {country}")
                        if venue.get('address'):
                            print(f"🏠 **Address:** {venue.get('address')}")
                        print("")
                    
                    # Show artists
                    artists = enriched_event.get('artists', [])
                    if artists:
                        print(f"🎵 **Artists ({len(artists)}):**")
                        for i, artist in enumerate(artists[:5], 1):
                            name = artist.get('name', 'Unknown Artist')
                            print(f"  {i}. **{name}**")
                            
                            # Show genres
                            genres = artist.get('genres', [])
                            if genres:
                                print(f"     🎭 Genres: {', '.join(genres)}")
                            
                            # Show country
                            country = artist.get('country')
                            if country:
                                print(f"     🏴 Country: {country}")
                                
                            # Show social media
                            social_media = artist.get('socialMedia', {})
                            if social_media:
                                platforms = []
                                for platform, url in social_media.items():
                                    if url:
                                        platforms.append(platform.title())
                                if platforms:
                                    print(f"     📱 Social Media: {', '.join(platforms)}")
                            
                            # Show Spotify
                            if artist.get('spotifyArtist'):
                                print(f"     🎧 Spotify: Available")
                            
                            print("")
                        
                        if len(artists) > 5:
                            print(f"     ... and {len(artists) - 5} more artists")
                        print("")
                    
                    # Show schedule
                    schedule = enriched_event.get('schedule', {})
                    if schedule and schedule.get('date'):
                        print(f"📅 **Date:** {schedule.get('date').upper()}")
                        if schedule.get('timezone'):
                            print(f"🕒 **Timezone:** {schedule.get('timezone')}")
                        print("")
                    
                    # Show metadata
                    metadata = enriched_event.get('enrichmentMetadata', {})
                    if metadata:
                        entities_processed = metadata.get('entitiesProcessed', 0)
                        sources_count = len(metadata.get('sources', []))
                        print(f"⚡ **Processing Summary:**")
                        print(f"   • Entities processed: {entities_processed}")
                        if sources_count > 0:
                            print(f"   • Web sources consulted: {sources_count}")
                else:
                    print("✅ Image processing completed!")
            
            print("="*60)
            
            # Also show the full response if verbose
            if args.verbose and workflow_result:
                print("\n" + "="*50)
                print("🔍 DETAILED RESPONSE:")
                print("="*50)
                print(json.dumps(workflow_result, indent=2, default=str))
                print("="*50)
            
            print(f"📊 Request ID: {result.get('request_id')}")
            print(f"⏱️  Execution Time: {result.get('execution_time_ms', 0):.1f}ms")
            print(f"🎯 Tokens Used: {result.get('tokens_used', 0)}")
            
            # Show cost summary (always show to demonstrate optimization)
            cost_summary = cost_tracker.format_cost_summary()
            if cost_summary:
                print(f"\n{cost_summary}")
            
            if args.output:
                print(f"💾 Results saved to: {args.output}")
        
        elif args.command == 'query':
            result = await cli.process_query(args.text)
            if result.get('status') == 'failed':
                return 1
            
            print("✅ Query processing completed!")
            print(f"📊 Request ID: {result.get('request_id')}")
            print(f"⏱️  Execution Time: {result.get('execution_time_ms', 0):.1f}ms")
            print(f"🎯 Tokens Used: {result.get('tokens_used', 0)}")
            
            if result.get('result'):
                print("\n📝 Results:")
                print(json.dumps(result.get('result'), indent=2, default=str))
        
        elif args.command == 'health':
            result = await cli.health_check()
            if result.get('status') in ['unhealthy', 'error']:
                return 1
        
        elif args.command == 'metrics':
            result = await cli.get_metrics()
            if result.get('error'):
                return 1
        
        elif args.command == 'interactive':
            await cli.interactive_mode()
        
        return 0
    
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        if args.verbose:
            traceback.print_exc()
        return 1
    
    finally:
        await cli.cleanup()
        # Give asyncio time to clean up
        await asyncio.sleep(0.1)


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)