"""
CLI client for De Onderbuik v2 API.
Beautiful command-line interface with rich output formatting.
"""

import asyncio
import click
import json
import sys
from pathlib import Path
from typing import List
from datetime import datetime

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
    from rich.text import Text
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

from sdk.python_client import (
    DeOnderbuikClient, APIConfig, DeOnderbuikAPIError,
    BatchProcessor
)


# Initialize Rich console
console = Console() if RICH_AVAILABLE else None


@click.group()
@click.option('--api-url', default='http://localhost:8000', 
              help='API base URL')
@click.option('--api-key', help='API key for authentication')
@click.option('--timeout', default=30, help='Request timeout in seconds')
@click.option('--verbose', '-v', is_flag=True, help='Verbose output')
@click.pass_context
def cli(ctx, api_url, api_key, timeout, verbose):
    """🚀 De Onderbuik v2 CLI - Event Intelligence Platform"""
    ctx.ensure_object(dict)
    
    # Store configuration
    ctx.obj['config'] = APIConfig(
        base_url=api_url,
        api_key=api_key,
        timeout=timeout
    )
    ctx.obj['verbose'] = verbose
    
    # Welcome message
    if RICH_AVAILABLE and not verbose:
        welcome_text = Text()
        welcome_text.append("🚀 De Onderbuik v2 CLI", style="bold blue")
        welcome_text.append(f" | API: {api_url}", style="dim")
        console.print(Panel(welcome_text, box=box.ROUNDED))


@cli.command()
@click.argument('image_path', type=click.Path(exists=True))
@click.option('--enrichment', '-e', default='standard',
              type=click.Choice(['basic', 'standard', 'comprehensive']),
              help='Enrichment level')
@click.option('--format', '-f', 'return_format', default='full',
              type=click.Choice(['minimal', 'summary', 'full']),
              help='Output format')
@click.option('--output', '-o', help='Save result to file')
@click.option('--show-costs', is_flag=True, help='Show cost breakdown')
@click.pass_context
def process(ctx, image_path, enrichment, return_format, output, show_costs):
    """🖼️ Process an image to extract event information."""
    
    async def run_process():
        try:
            # Show processing status
            if RICH_AVAILABLE:
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    console=console
                ) as progress:
                    task = progress.add_task("Processing image...", total=None)
                    
                    async with DeOnderbuikClient(ctx.obj['config']) as client:
                        result = await client.process_image(
                            image_path=image_path,
                            enrichment_level=enrichment,
                            return_format=return_format
                        )
                    
                    progress.update(task, description="✅ Processing complete!")
            else:
                click.echo("Processing image...")
                async with DeOnderbuikClient(ctx.obj['config']) as client:
                    result = await client.process_image(
                        image_path=image_path,
                        enrichment_level=enrichment,
                        return_format=return_format
                    )
                click.echo("✅ Processing complete!")
            
            # Display results
            display_processing_result(result, show_costs, ctx.obj['verbose'])
            
            # Save to file if requested
            if output:
                save_result_to_file(result, output)
                click.echo(f"💾 Result saved to: {output}")
                
        except DeOnderbuikAPIError as e:
            error_msg = f"❌ API Error: {e}"
            if e.status_code:
                error_msg += f" (HTTP {e.status_code})"
            
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
            
        except Exception as e:
            error_msg = f"❌ Error: {str(e)}"
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
    
    asyncio.run(run_process())


@cli.command()
@click.argument('query')
@click.option('--limit', '-l', default=10, help='Maximum results')
@click.option('--metadata', is_flag=True, help='Include enrichment metadata')
@click.option('--intent', help='Intent hint: structured, semantic, entity_lookup, hybrid')
@click.option('--output', '-o', help='Save results to file')
@click.option('--format', 'output_format', default='table',
              type=click.Choice(['table', 'json', 'list']),
              help='Output format')
@click.pass_context
def query(ctx, query, limit, metadata, intent, output, output_format):
    """🔍 Query events using natural language."""
    
    async def run_query():
        try:
            if RICH_AVAILABLE:
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    console=console
                ) as progress:
                    task = progress.add_task("Searching events...", total=None)
                    
                    async with DeOnderbuikClient(ctx.obj['config']) as client:
                        result = await client.query_events(
                            query=query,
                            limit=limit,
                            include_metadata=metadata,
                            intent_hint=intent
                        )
                    
                    progress.update(task, description="✅ Search complete!")
            else:
                click.echo("Searching events...")
                async with DeOnderbuikClient(ctx.obj['config']) as client:
                    result = await client.query_events(
                        query=query,
                        limit=limit,
                        include_metadata=metadata,
                        intent_hint=intent
                    )
                click.echo("✅ Search complete!")
            
            # Display results
            display_query_results(result, output_format, ctx.obj['verbose'])
            
            # Save to file if requested
            if output:
                save_result_to_file(result, output)
                click.echo(f"💾 Results saved to: {output}")
                
        except DeOnderbuikAPIError as e:
            error_msg = f"❌ Query Error: {e}"
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
    
    asyncio.run(run_query())


@cli.command()
@click.argument('event_id')
@click.option('--enrichment', is_flag=True, help='Include enrichment metadata')
@click.option('--output', '-o', help='Save result to file')
@click.pass_context
def get_event(ctx, event_id, enrichment, output):
    """📄 Get specific event by ID."""
    
    async def run_get_event():
        try:
            async with DeOnderbuikClient(ctx.obj['config']) as client:
                result = await client.get_event(
                    event_id=event_id,
                    include_enrichment=enrichment
                )
            
            # Display result
            display_event_details(result, ctx.obj['verbose'])
            
            # Save to file if requested
            if output:
                save_result_to_file(result, output)
                click.echo(f"💾 Event saved to: {output}")
                
        except DeOnderbuikAPIError as e:
            if e.status_code == 404:
                error_msg = f"❌ Event not found: {event_id}"
            else:
                error_msg = f"❌ Error: {e}"
            
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
    
    asyncio.run(run_get_event())


@cli.command()
@click.pass_context
def health(ctx):
    """🏥 Check API health status."""
    
    async def run_health():
        try:
            async with DeOnderbuikClient(ctx.obj['config']) as client:
                health_data = await client.get_health()
            
            display_health_status(health_data, ctx.obj['verbose'])
            
        except DeOnderbuikAPIError as e:
            error_msg = f"❌ Health check failed: {e}"
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
    
    asyncio.run(run_health())


@cli.command()
@click.option('--hours', '-h', default=24, help='Hours of data to analyze')
@click.option('--output', '-o', help='Save analytics to file')
@click.pass_context
def analytics(ctx, hours, output):
    """📊 Get cost analytics and recommendations."""
    
    async def run_analytics():
        try:
            async with DeOnderbuikClient(ctx.obj['config']) as client:
                analytics_data = await client.get_cost_analytics(hours=hours)
            
            display_cost_analytics(analytics_data, ctx.obj['verbose'])
            
            # Save to file if requested
            if output:
                save_result_to_file(analytics_data, output)
                click.echo(f"💾 Analytics saved to: {output}")
                
        except DeOnderbuikAPIError as e:
            error_msg = f"❌ Analytics error: {e}"
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
    
    asyncio.run(run_analytics())


@cli.command()
@click.pass_context
def chat(ctx):
    """💬 Start interactive conversational mode."""
    
    async def run_chat():
        from sdk.conversational_cli import ConversationalCLI
        
        cli_instance = ConversationalCLI(
            api_url=ctx.obj['config'].base_url,
            api_key=ctx.obj['config'].api_key
        )
        await cli_instance.start_conversation()
    
    try:
        asyncio.run(run_chat())
    except KeyboardInterrupt:
        if RICH_AVAILABLE:
            console.print("\n👋 Goodbye!", style="bold blue")
        else:
            click.echo("\n👋 Goodbye!")


@cli.command()
@click.argument('image_directory', type=click.Path(exists=True))
@click.option('--pattern', default='*.{jpg,jpeg,png}', help='File pattern to match')
@click.option('--concurrent', '-c', default=3, help='Max concurrent processing')
@click.option('--enrichment', '-e', default='standard',
              type=click.Choice(['basic', 'standard', 'comprehensive']),
              help='Enrichment level')
@click.option('--output-dir', '-o', help='Output directory for results')
@click.pass_context
def batch(ctx, image_directory, pattern, concurrent, enrichment, output_dir):
    """📁 Batch process multiple images from directory."""
    
    async def run_batch():
        try:
            # Find image files
            image_dir = Path(image_directory)
            image_files = []
            
            # Support multiple extensions
            extensions = ['*.jpg', '*.jpeg', '*.png', '*.JPG', '*.JPEG', '*.PNG']
            for ext in extensions:
                image_files.extend(image_dir.glob(ext))
            
            if not image_files:
                click.echo(f"❌ No image files found in {image_directory}")
                sys.exit(1)
            
            click.echo(f"📁 Found {len(image_files)} images to process")
            
            # Create batch processor
            async with DeOnderbuikClient(ctx.obj['config']) as client:
                batch_processor = BatchProcessor(client, max_concurrent=concurrent)
                
                if RICH_AVAILABLE:
                    with Progress(
                        TextColumn("[progress.description]"),
                        BarColumn(),
                        TextColumn("[progress.percentage]"),
                        console=console
                    ) as progress:
                        task = progress.add_task("Processing images...", total=len(image_files))
                        
                        results = await batch_processor.process_images_batch(
                            image_paths=[str(f) for f in image_files],
                            enrichment_level=enrichment,
                            return_format="summary"
                        )
                        
                        progress.update(task, completed=len(image_files))
                else:
                    click.echo("Processing images...")
                    results = await batch_processor.process_images_batch(
                        image_paths=[str(f) for f in image_files],
                        enrichment_level=enrichment,
                        return_format="summary"
                    )
                    click.echo("✅ Batch processing complete!")
            
            # Display batch results
            display_batch_results(results, ctx.obj['verbose'])
            
            # Save results if output directory specified
            if output_dir:
                save_batch_results(results, output_dir)
                click.echo(f"💾 Results saved to: {output_dir}")
                
        except Exception as e:
            error_msg = f"❌ Batch processing error: {str(e)}"
            if RICH_AVAILABLE:
                console.print(error_msg, style="bold red")
            else:
                click.echo(error_msg, err=True)
            sys.exit(1)
    
    asyncio.run(run_batch())


# Display functions
def display_processing_result(result: dict, show_costs: bool, verbose: bool):
    """Display image processing results."""
    if not result.get('success'):
        error_msg = f"❌ Processing failed: {result.get('error', 'Unknown error')}"
        if RICH_AVAILABLE:
            console.print(error_msg, style="bold red")
        else:
            click.echo(error_msg)
        return
    
    data = result.get('data', {})
    metadata = result.get('metadata', {})
    
    if RICH_AVAILABLE:
        # Rich formatted output
        table = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
        table.add_column("🎯 Property", style="cyan")
        table.add_column("Value", style="white")
        
        # Basic information
        extracted = data.get('extracted_data', {})
        table.add_row("Event Name", extracted.get('event_name', 'N/A'))
        table.add_row("Date", extracted.get('date', 'N/A'))
        table.add_row("Venue", extracted.get('venue', {}).get('name', 'N/A'))
        
        # Entities
        entities = extracted.get('entities', [])
        if entities:
            entity_names = [e.get('name', 'Unknown') for e in entities]
            table.add_row("Entities", ", ".join(entity_names))
        
        # Price
        price = extracted.get('price', {})
        if price:
            price_str = f"{price.get('currency', '')} {price.get('amount', 'N/A')}"
            table.add_row("Price", price_str)
        
        # Metadata
        table.add_row("Confidence", f"{extracted.get('confidence', 0):.2f}")
        table.add_row("Duplicate", "Yes" if metadata.get('duplicate_detected') else "No")
        table.add_row("Processing Time", f"{result.get('processing_time_ms', 0):.0f}ms")
        
        console.print(Panel(table, title="🎉 Event Extraction Results", border_style="green"))
        
        # Show costs if requested
        if show_costs:
            display_cost_breakdown(result.get('cost_breakdown', {}))
            
        # Show enrichment if available
        enrichment = data.get('enrichment', {})
        if enrichment and verbose:
            display_enrichment_data(enrichment)
    
    else:
        # Simple text output
        click.echo(f"\n🎉 Event Extraction Results:")
        click.echo(f"  Event: {extracted.get('event_name', 'N/A')}")
        click.echo(f"  Date: {extracted.get('date', 'N/A')}")
        click.echo(f"  Venue: {extracted.get('venue', {}).get('name', 'N/A')}")
        click.echo(f"  Confidence: {extracted.get('confidence', 0):.2f}")
        click.echo(f"  Processing: {result.get('processing_time_ms', 0):.0f}ms")
        
        if show_costs:
            cost_breakdown = result.get('cost_breakdown', {})
            total_cost = sum(cost_breakdown.values()) if cost_breakdown else 0
            click.echo(f"  Total Cost: ${total_cost:.4f}")


def display_query_results(result: dict, output_format: str, verbose: bool):
    """Display query results."""
    if not result.get('success'):
        error_msg = f"❌ Query failed: {result.get('error', 'Unknown error')}"
        if RICH_AVAILABLE:
            console.print(error_msg, style="bold red")
        else:
            click.echo(error_msg)
        return
    
    data = result.get('data', {})
    results = data.get('results', [])
    metadata = result.get('metadata', {})
    
    if not results:
        if RICH_AVAILABLE:
            console.print("🔍 No events found matching your query", style="yellow")
        else:
            click.echo("🔍 No events found matching your query")
        return
    
    if output_format == 'json':
        click.echo(json.dumps(result, indent=2))
        return
    
    if RICH_AVAILABLE and output_format == 'table':
        # Rich table output
        table = Table(show_header=True, header_style="bold cyan", box=box.SIMPLE)
        table.add_column("Event", style="white", width=25)
        table.add_column("Date", style="blue", width=12)
        table.add_column("Venue", style="green", width=20)
        table.add_column("Price", style="yellow", width=8)
        table.add_column("Confidence", style="magenta", width=10)
        
        for event in results:
            price = event.get('price', {})
            price_str = f"{price.get('currency', '')} {price.get('amount', 'N/A')}"
            
            table.add_row(
                event.get('event_name', 'N/A')[:25],
                event.get('date', 'N/A')[:12],
                event.get('venue', {}).get('name', 'N/A')[:20],
                price_str,
                f"{event.get('confidence', 0):.2f}"
            )
        
        console.print(Panel(table, title=f"🔍 Query Results ({len(results)} found)", border_style="blue"))
        
        # Show query info
        intent_type = metadata.get('intent_type', 'unknown')
        processing_time = result.get('processing_time_ms', 0)
        
        info_text = Text()
        info_text.append(f"Query: ", style="dim")
        info_text.append(f"{data.get('query', '')}", style="white")
        info_text.append(f" | Intent: ", style="dim")
        info_text.append(f"{intent_type}", style="cyan")
        info_text.append(f" | Time: ", style="dim")
        info_text.append(f"{processing_time:.0f}ms", style="yellow")
        
        console.print(info_text)
    
    else:
        # Simple list output
        click.echo(f"\n🔍 Query Results ({len(results)} found):")
        for i, event in enumerate(results, 1):
            click.echo(f"  {i}. {event.get('event_name', 'N/A')}")
            click.echo(f"     📅 {event.get('date', 'N/A')}")
            click.echo(f"     📍 {event.get('venue', {}).get('name', 'N/A')}")
            
            price = event.get('price', {})
            if price:
                click.echo(f"     💰 {price.get('currency', '')} {price.get('amount', 'N/A')}")


def display_health_status(health_data: dict, verbose: bool):
    """Display API health status."""
    if RICH_AVAILABLE:
        # Get overall status
        status = health_data.get('status', 'unknown')
        status_color = {
            'healthy': 'green',
            'degraded': 'yellow', 
            'unhealthy': 'red'
        }.get(status, 'white')
        
        # Create status panel
        status_text = Text()
        status_text.append("🏥 API Health: ", style="white")
        status_text.append(status.upper(), style=f"bold {status_color}")
        
        version = health_data.get('version', 'unknown')
        uptime = health_data.get('uptime_seconds', 0)
        uptime_str = f"{int(uptime // 3600)}h {int((uptime % 3600) // 60)}m"
        
        status_text.append(f" | Version: {version} | Uptime: {uptime_str}", style="dim")
        
        console.print(Panel(status_text, box=box.ROUNDED))
        
        # Services table
        services = health_data.get('services', {})
        if services:
            table = Table(show_header=True, header_style="bold blue", box=box.SIMPLE)
            table.add_column("🔧 Service", style="cyan")
            table.add_column("Status", style="white")
            
            for service, service_status in services.items():
                status_emoji = {
                    'healthy': '🟢',
                    'degraded': '🟡',
                    'unhealthy': '🔴'
                }.get(service_status, '⚪')
                
                table.add_row(service.title(), f"{status_emoji} {service_status}")
            
            console.print(table)
        
        # Cost summary if available
        cost_summary = health_data.get('cost_summary')
        if cost_summary and verbose:
            display_cost_breakdown(cost_summary)
    
    else:
        # Simple text output
        status = health_data.get('status', 'unknown')
        click.echo(f"🏥 API Health: {status.upper()}")
        
        services = health_data.get('services', {})
        for service, service_status in services.items():
            click.echo(f"  {service}: {service_status}")


def display_cost_breakdown(cost_data: dict):
    """Display cost breakdown information."""
    if not cost_data:
        return
    
    if RICH_AVAILABLE:
        table = Table(show_header=True, header_style="bold yellow", box=box.SIMPLE)
        table.add_column("💰 Service", style="cyan")
        table.add_column("Cost (USD)", style="white")
        table.add_column("Percentage", style="yellow")
        
        total_cost = sum(cost_data.values()) if isinstance(cost_data, dict) else 0
        
        for service, cost in sorted(cost_data.items(), key=lambda x: x[1], reverse=True):
            percentage = (cost / total_cost * 100) if total_cost > 0 else 0
            table.add_row(
                service,
                f"${cost:.4f}",
                f"{percentage:.1f}%"
            )
        
        if total_cost > 0:
            table.add_row("", "", "")  # Separator
            table.add_row("TOTAL", f"${total_cost:.4f}", "100.0%")
        
        console.print(Panel(table, title="💰 Cost Breakdown", border_style="yellow"))
    
    else:
        click.echo("\n💰 Cost Breakdown:")
        total_cost = sum(cost_data.values()) if isinstance(cost_data, dict) else 0
        
        for service, cost in sorted(cost_data.items(), key=lambda x: x[1], reverse=True):
            percentage = (cost / total_cost * 100) if total_cost > 0 else 0
            click.echo(f"  {service}: ${cost:.4f} ({percentage:.1f}%)")
        
        if total_cost > 0:
            click.echo(f"  TOTAL: ${total_cost:.4f}")


def display_enrichment_data(enrichment: dict):
    """Display enrichment metadata."""
    if not enrichment:
        return
    
    if RICH_AVAILABLE:
        table = Table(show_header=True, header_style="bold green", box=box.SIMPLE)
        table.add_column("🔍 Enrichment", style="cyan")
        table.add_column("Data", style="white")
        
        for key, value in enrichment.items():
            if isinstance(value, list):
                value_str = ", ".join(str(v) for v in value)
            else:
                value_str = str(value)
            
            table.add_row(key.replace('_', ' ').title(), value_str[:50])
        
        console.print(Panel(table, title="🔍 Enrichment Data", border_style="green"))
    
    else:
        click.echo("\n🔍 Enrichment Data:")
        for key, value in enrichment.items():
            click.echo(f"  {key}: {value}")


def display_event_details(result: dict, verbose: bool):
    """Display detailed event information."""
    # Similar to display_processing_result but for single event
    data = result.get('data', {})
    
    if RICH_AVAILABLE:
        # Create detailed event display
        event_info = []
        event_info.append(f"📅 Event: {data.get('event_name', 'N/A')}")
        event_info.append(f"📍 Venue: {data.get('venue', {}).get('name', 'N/A')}")
        event_info.append(f"🗓️ Date: {data.get('date', 'N/A')}")
        
        price = data.get('price', {})
        if price:
            event_info.append(f"💰 Price: {price.get('currency', '')} {price.get('amount', 'N/A')}")
        
        event_text = "\n".join(event_info)
        console.print(Panel(event_text, title="📄 Event Details", border_style="blue"))
        
        # Show entities
        entities = data.get('entities', [])
        if entities and verbose:
            entity_table = Table(box=box.SIMPLE)
            entity_table.add_column("Name", style="white")
            entity_table.add_column("Type", style="cyan")
            entity_table.add_column("Role", style="yellow")
            
            for entity in entities:
                entity_table.add_row(
                    entity.get('name', 'N/A'),
                    entity.get('type', 'N/A'),
                    entity.get('role', 'N/A')
                )
            
            console.print(Panel(entity_table, title="👥 Entities", border_style="cyan"))
    
    else:
        click.echo(f"\n📄 Event Details:")
        click.echo(f"  Event: {data.get('event_name', 'N/A')}")
        click.echo(f"  Venue: {data.get('venue', {}).get('name', 'N/A')}")
        click.echo(f"  Date: {data.get('date', 'N/A')}")


def display_batch_results(results: List[dict], verbose: bool):
    """Display batch processing results."""
    successful = [r for r in results if r.get('success')]
    failed = [r for r in results if not r.get('success')]
    
    if RICH_AVAILABLE:
        # Summary panel
        summary_text = Text()
        summary_text.append(f"✅ Successful: {len(successful)}", style="green")
        summary_text.append(f" | ❌ Failed: {len(failed)}", style="red")
        summary_text.append(f" | Total: {len(results)}", style="white")
        
        console.print(Panel(summary_text, title="📊 Batch Results Summary", border_style="blue"))
        
        # Show failed files if any
        if failed and verbose:
            fail_table = Table(box=box.SIMPLE)
            fail_table.add_column("Failed File", style="red")
            fail_table.add_column("Error", style="white")
            
            for fail_result in failed[:10]:  # Show first 10 failures
                fail_table.add_row(
                    Path(fail_result.get('image_path', '')).name,
                    fail_result.get('error', 'Unknown error')[:50]
                )
            
            console.print(fail_table)
    
    else:
        click.echo(f"\n📊 Batch Results:")
        click.echo(f"  ✅ Successful: {len(successful)}")
        click.echo(f"  ❌ Failed: {len(failed)}")
        click.echo(f"  📁 Total: {len(results)}")


def display_cost_analytics(analytics_data: dict, verbose: bool):
    """Display cost analytics and recommendations."""
    if not analytics_data.get('success'):
        error_msg = f"❌ Analytics failed: {analytics_data.get('error', 'Unknown error')}"
        if RICH_AVAILABLE:
            console.print(error_msg, style="bold red")
        else:
            click.echo(error_msg)
        return
    
    data = analytics_data.get('data', {})
    analytics = data.get('analytics', {})
    optimization = data.get('optimization', {})
    
    if RICH_AVAILABLE:
        # Cost summary
        summary_table = Table(box=box.SIMPLE)
        summary_table.add_column("📊 Metric", style="cyan")
        summary_table.add_column("Value", style="white")
        
        summary_table.add_row("Total Cost", f"${analytics.get('total_cost_usd', 0):.4f}")
        summary_table.add_row("Requests", str(analytics.get('request_count', 0)))
        summary_table.add_row("Avg per Request", f"${analytics.get('average_cost_per_request', 0):.4f}")
        
        console.print(Panel(summary_table, title="💰 Cost Analytics", border_style="yellow"))
        
        # Service breakdown
        service_breakdown = analytics.get('service_breakdown', {})
        if service_breakdown:
            display_cost_breakdown(service_breakdown)
        
        # Recommendations
        recommendations = optimization.get('recommendations', [])
        if recommendations:
            rec_text = Text()
            for i, rec in enumerate(recommendations[:5], 1):
                priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(rec.get('priority'), "ℹ️")
                rec_text.append(f"{i}. {priority_emoji} {rec.get('message', '')}\n", style="white")
                rec_text.append(f"   💡 {rec.get('suggestion', '')}\n", style="dim")
            
            console.print(Panel(rec_text, title="💡 Optimization Recommendations", border_style="green"))
    
    else:
        click.echo(f"\n💰 Cost Analytics:")
        click.echo(f"  Total Cost: ${analytics.get('total_cost_usd', 0):.4f}")
        click.echo(f"  Requests: {analytics.get('request_count', 0)}")
        click.echo(f"  Avg per Request: ${analytics.get('average_cost_per_request', 0):.4f}")


def save_result_to_file(result: dict, output_path: str):
    """Save result to JSON file."""
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)


def save_batch_results(results: List[dict], output_dir: str):
    """Save batch results to directory."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Save individual results
    for result in results:
        if result.get('success'):
            filename = Path(result.get('image_path', 'unknown')).stem + '_result.json'
            result_file = output_path / filename
            
            with open(result_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
    
    # Save summary
    summary = {
        "total_processed": len(results),
        "successful": len([r for r in results if r.get('success')]),
        "failed": len([r for r in results if not r.get('success')]),
        "timestamp": datetime.utcnow().isoformat(),
        "results": results
    }
    
    summary_file = output_path / 'batch_summary.json'
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)


if __name__ == '__main__':
    cli()
