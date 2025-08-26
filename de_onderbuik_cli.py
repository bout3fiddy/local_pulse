#!/usr/bin/env python3
"""
De Onderbuik V2 CLI - Command Line Interface for Local Pulse V2 Architecture

This script provides a command-line interface for the V2 de_onderbuik system,
offering image processing, conversational queries, and system monitoring.

Usage:
    poetry run python de_onderbuik_cli.py image /path/to/image.jpg
    poetry run python de_onderbuik_cli.py query "Find electronic music events"
    poetry run python de_onderbuik_cli.py health
    poetry run python de_onderbuik_cli.py interactive
"""

import asyncio
import json
import logging
import os
import sys
import time
import argparse
from pathlib import Path
from typing import Dict, Any, Optional
import traceback
import base64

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
from de_onderbuik.utils.cost_tracker import cost_tracker


class DeOnderbuikCLI:
    """Command-line interface for the V2 de_onderbuik system."""
    
    def __init__(self):
        """Initialize the CLI."""
        self.orchestrator = None
        self.verbose = False
        self.logger = logging.getLogger(__name__)
    
    def _setup_logging(self, verbose: bool = False):
        """Set up logging configuration."""
        # Clear existing handlers
        logging.root.handlers.clear()
        
        # Create simple formatter
        if verbose:
            formatter = logging.Formatter(
                '%(asctime)s | %(name)s:%(lineno)d | %(levelname)s | %(message)s',
                datefmt='%H:%M:%S'
            )
            level = logging.DEBUG
        else:
            formatter = logging.Formatter(
                '%(asctime)s | %(levelname)s | %(message)s',
                datefmt='%H:%M:%S'
            )
            level = logging.INFO
        
        # Create console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        console_handler.setLevel(level)
        
        # Configure root logger
        logging.root.setLevel(level)
        logging.root.addHandler(console_handler)
        
        # Configure module loggers
        logging.getLogger('de_onderbuik').setLevel(level)
        
        # Suppress noisy loggers
        from de_onderbuik.utils.logging_config import _suppress_noisy_loggers
        _suppress_noisy_loggers()
    
    async def initialize(self, verbose: bool = False) -> bool:
        """Initialize the MasterOrchestrator with all agents."""
        try:
            self.verbose = verbose
            self._setup_logging(verbose)
            
            self.logger.info("Initializing De Onderbuik V2 System")
            
            # Check API keys
            api_keys = {
                'OpenRouter': os.getenv("OPENROUTER_API_KEY"),
                'Replicate': os.getenv("REPLICATE_API_KEY"),
                'Tavily': os.getenv("TAVILY_API_KEY")
            }
            
            for name, key in api_keys.items():
                status = "Found" if key else "Missing"
                self.logger.debug(f"{name} API Key: {status}")
            
            # Initialize orchestrator
            project_id = os.getenv("GCP_PROJECT_ID", "localpulse-469114")
            self.orchestrator = MasterOrchestrator(
                project_id=project_id,
                enable_caching=True,
                openrouter_api_key=api_keys['OpenRouter']
            )
            
            await self.orchestrator.initialize()
            self.logger.info("System initialization complete")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize system: {e}")
            if verbose:
                traceback.print_exc()
            return False
    
    async def process_image(self, image_path: str, output_dir: Optional[str] = None) -> Dict[str, Any]:
        """Process an image through the V2 pipeline."""
        try:
            if not os.path.exists(image_path):
                raise FileNotFoundError(f"Image file not found: {image_path}")
            
            self.logger.info(f"Processing image: {image_path}")
            self.logger.debug(f"Image size: {os.path.getsize(image_path)} bytes")
            
            # Read and encode image
            with open(image_path, 'rb') as f:
                image_data = f.read()
            image_b64 = base64.b64encode(image_data).decode('utf-8')
            
            # Create request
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
            
            # Process request
            response = await self.orchestrator.process_orchestrator_request(request)
            
            self.logger.debug(f"Response status: {response.get('status')}")
            if response.get('error'):
                self.logger.warning(f"Response error: {response.get('error')}")
            
            # Save results if requested
            if output_dir:
                self._save_results(response, output_dir, image_path)
            
            return response
            
        except Exception as e:
            error_msg = f"Failed to process image: {e}"
            self.logger.error(error_msg)
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg, "status": "failed"}
    
    def _save_results(self, response: Dict[str, Any], output_dir: str, image_path: str):
        """Save processing results to file."""
        os.makedirs(output_dir, exist_ok=True)
        output_file = os.path.join(
            output_dir, 
            f"{Path(image_path).stem}_v2_result.json"
        )
        with open(output_file, 'w') as f:
            json.dump(response, f, indent=2, default=str)
        self.logger.info(f"Results saved to: {output_file}")
    
    async def process_query(self, query: str) -> Dict[str, Any]:
        """Process a conversational query through the V2 pipeline."""
        try:
            if not query.strip():
                raise ValueError("Query cannot be empty")
            
            self.logger.info(f"Processing query: {query}")
            
            # Create request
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
            
            # Process request
            response = await self.orchestrator.process_orchestrator_request(request)
            return response
            
        except Exception as e:
            error_msg = f"Failed to process query: {e}"
            self.logger.error(error_msg)
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg, "status": "failed"}
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform system health check."""
        try:
            self.logger.info("Performing system health check")
            
            task = AgentTask(
                task_id=f"health_{int(time.time())}",
                capability="health_check",
                payload={}
            )
            
            result = await self.orchestrator.execute(task)
            
            if result.status == TaskStatus.SUCCESS:
                health_data = result.result
                self.logger.info("Health check completed successfully")
                return health_data
            else:
                error_msg = f"Health check failed: {result.error}"
                self.logger.error(error_msg)
                return {"error": error_msg, "status": "unhealthy"}
            
        except Exception as e:
            error_msg = f"Health check error: {e}"
            self.logger.error(error_msg)
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg, "status": "error"}
    
    async def get_metrics(self) -> Dict[str, Any]:
        """Get comprehensive system metrics."""
        try:
            self.logger.info("Collecting system metrics")
            
            task = AgentTask(
                task_id=f"metrics_{int(time.time())}",
                capability="get_metrics",
                payload={}
            )
            
            result = await self.orchestrator.execute(task)
            
            if result.status == TaskStatus.SUCCESS:
                metrics = result.result
                self.logger.info("Metrics collection completed")
                return metrics
            else:
                error_msg = f"Metrics collection failed: {result.error}"
                self.logger.error(error_msg)
                return {"error": error_msg}
            
        except Exception as e:
            error_msg = f"Metrics error: {e}"
            self.logger.error(error_msg)
            if self.verbose:
                traceback.print_exc()
            return {"error": error_msg}
    
    async def interactive_mode(self):
        """Run interactive CLI mode."""
        print("De Onderbuik V2 Interactive Mode")
        print("Commands: image <path>, query <text>, health, metrics, help, quit")
        print("-" * 60)
        
        commands = {
            'help': self._show_help,
            'health': self.health_check,
            'metrics': self.get_metrics
        }
        
        while True:
            try:
                user_input = input("\nde_onderbuik> ").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("Goodbye!")
                    break
                
                # Handle simple commands
                if user_input.lower() in commands:
                    result = await commands[user_input.lower()]()
                    if isinstance(result, dict) and result.get('status') in ['unhealthy', 'error']:
                        print(f"Command failed: {result.get('error', 'Unknown error')}")
                
                # Handle parameterized commands
                elif user_input.startswith('image '):
                    image_path = user_input[6:].strip()
                    result = await self.process_image(image_path)
                    self._print_result_summary(result, "Image processed")
                
                elif user_input.startswith('query '):
                    query = user_input[6:].strip()
                    result = await self.process_query(query)
                    self._print_result_summary(result, "Query processed")
                
                else:
                    print(f"Unknown command: {user_input}")
                    print("Type 'help' for available commands")
            
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")
    
    def _show_help(self):
        """Show help information."""
        print("\nAvailable commands:")
        print("  image <path>     - Process an image file")
        print("  query <text>     - Process a conversational query")
        print("  health          - Check system health")
        print("  metrics         - Show system metrics")
        print("  help            - Show this help")
        print("  quit            - Exit interactive mode")
    
    def _print_result_summary(self, result: Dict[str, Any], action: str):
        """Print a summary of processing results."""
        if result.get('status') == 'failed':
            print(f"{action} failed: {result.get('error', 'Unknown error')}")
        else:
            print(f"{action} successfully!")
            if result.get('result'):
                print(f"Result size: {len(str(result.get('result')))} characters")
    
    def _extract_enriched_event(self, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Extract enriched event data from nested result structure."""
        def find_enriched_event(obj, depth=0):
            if depth > 5:  # Prevent infinite recursion
                return None
            if isinstance(obj, dict):
                if 'enriched_event' in obj:
                    return obj['enriched_event']
                for value in obj.values():
                    found = find_enriched_event(value, depth + 1)
                    if found:
                        return found
            elif isinstance(obj, (list, tuple)):
                for item in obj:
                    found = find_enriched_event(item, depth + 1)
                    if found:
                        return found
            return None
        
        return find_enriched_event(result)
    
    def _format_event_summary(self, enriched_event: Dict[str, Any]) -> str:
        """Format enriched event data into a readable summary."""
        lines = ["Event Processing Complete!\n"]
        
        # Event info
        event = enriched_event.get('event', {})
        if event.get('name'):
            lines.append(f"Event: {event['name']}")
            if event.get('description'):
                lines.append(f"Description: {event['description']}")
            lines.append(f"Category: {event.get('category', 'music')}\n")
        
        # Venue info
        venue = enriched_event.get('venue', {})
        if venue.get('name'):
            lines.append(f"Venue: {venue['name']}")
            location = venue.get('location', {})
            if location:
                city = location.get('city', '')
                country = location.get('country', '')
                if city or country:
                    lines.append(f"Location: {city}, {country}")
            if venue.get('address'):
                lines.append(f"Address: {venue['address']}\n")
        
        # Artists
        artists = enriched_event.get('artists', [])
        if artists:
            lines.append(f"Artists ({len(artists)}):")
            for i, artist in enumerate(artists[:3], 1):  # Show first 3
                name = artist.get('name', 'Unknown Artist')
                lines.append(f"  {i}. {name}")
                genres = artist.get('genres', [])
                if genres:
                    lines.append(f"     Genres: {', '.join(genres)}")
            if len(artists) > 3:
                lines.append(f"     ... and {len(artists) - 3} more artists\n")
        
        # Schedule
        schedule = enriched_event.get('schedule', {})
        if schedule.get('date'):
            lines.append(f"Date: {schedule['date'].upper()}")
            if schedule.get('timezone'):
                lines.append(f"Timezone: {schedule['timezone']}\n")
        
        return '\n'.join(lines)
    
    async def cleanup(self):
        """Clean up resources."""
        if self.orchestrator:
            await self.orchestrator.shutdown()
        
        # Clean up aiohttp sessions
        try:
            import gc
            import aiohttp
            
            for obj in gc.get_objects():
                if isinstance(obj, aiohttp.ClientSession) and not obj.closed:
                        await obj.close()
            
            gc.collect()
        except Exception as e:
            self.logger.warning(f"Error during session cleanup: {e}")


def _create_parser():
    """Create and configure argument parser."""
    parser = argparse.ArgumentParser(
        description="De Onderbuik V2 CLI - Local Pulse V2 Architecture",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose output')
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Commands
    image_parser = subparsers.add_parser('image', help='Process an image')
    image_parser.add_argument('path', help='Path to image file')
    image_parser.add_argument('--output', '-o', help='Output directory for results')
    
    query_parser = subparsers.add_parser('query', help='Process a conversational query')
    query_parser.add_argument('text', help='Query text')
    
    subparsers.add_parser('health', help='Check system health')
    subparsers.add_parser('metrics', help='Show system metrics')
    subparsers.add_parser('interactive', help='Start interactive mode')
    
    return parser


def _display_image_result(cli: DeOnderbuikCLI, result: Dict[str, Any], verbose: bool):
    """Display image processing results."""
    print("\n" + "="*60)
    print("PROCESSING COMPLETE - FINAL RESULT:")
    print("="*60)
    
    # Try to get formatted response from LLM formatter
    workflow_result = result.get('result') or {}
    response_data = workflow_result.get('response') or {}
    
    # Check for new LLM formatter response
    formatted_response = response_data.get('formatted_response')
    # Fallback to old format for compatibility
    formatted_message = response_data.get('formatted_message') or workflow_result.get('formatted_message')
    
    if formatted_response:
        print(formatted_response)
    elif formatted_message:
        print(formatted_message)
    else:
        # Extract and format enriched event data
        enriched_event = cli._extract_enriched_event(result)
        if enriched_event:
            print(cli._format_event_summary(enriched_event))
        else:
            print("Image processing completed!")
    
    print("="*60)
    
    # Show detailed response if verbose
    if verbose and workflow_result:
        print(f"\nDetailed Response:\n{json.dumps(workflow_result, indent=2, default=str)}")
    
    # Show summary stats
    print(f"Request ID: {result.get('request_id')}")
    print(f"Execution Time: {result.get('execution_time_ms', 0):.1f}ms")
    print(f"Tokens Used: {result.get('tokens_used', 0)}")
    
    # Show cost summary
    cost_summary = cost_tracker.format_cost_summary()
    if cost_summary:
        print(f"\n{cost_summary}")


async def main():
    """Main CLI entry point."""
    parser = _create_parser()
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 0
    
    cli = DeOnderbuikCLI()
    
    try:
        # Initialize system
        if not await cli.initialize(verbose=args.verbose):
            print("Failed to initialize system")
            return 1
        
        # Execute commands
        if args.command == 'image':
            result = await cli.process_image(args.path, args.output)
            if result.get('status') == 'failed':
                return 1
            _display_image_result(cli, result, args.verbose)
            if args.output:
                print(f"Results saved to: {args.output}")
        
        elif args.command == 'query':
            result = await cli.process_query(args.text)
            if result.get('status') == 'failed':
                return 1
            print("Query processing completed!")
            if result.get('result'):
                print(f"Results:\n{json.dumps(result.get('result'), indent=2, default=str)}")
        
        elif args.command == 'health':
            result = await cli.health_check()
            return 1 if result.get('status') in ['unhealthy', 'error'] else 0
        
        elif args.command == 'metrics':
            result = await cli.get_metrics()
            return 1 if result.get('error') else 0
        
        elif args.command == 'interactive':
            await cli.interactive_mode()
        
        return 0
    
    except Exception as e:
        print(f"Unexpected error: {e}")
        if args.verbose:
            traceback.print_exc()
        return 1
    
    finally:
        await cli.cleanup()
        await asyncio.sleep(0.1)


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)