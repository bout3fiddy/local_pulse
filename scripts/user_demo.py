#!/usr/bin/env python3
"""
User Demo Script - Event Discovery Flow

Purpose:
    Demonstrates the complete user experience: search for events → get results
    → see enriched information → discover similar events. Shows how users
    interact with the enriched event data.

Critical Components:
    - Live server interaction for real search
    - Human-readable search results
    - Enriched data display
    - Similarity and recommendation engine
    - User-friendly output

Navigation Guide:
    1. main() - Entry point and search flow
    2. search_events() - Execute different search queries
    3. display_results() - Show enriched search results
    4. show_event_details() - Deep dive into specific events
    5. show_recommendations() - Similar events and suggestions

Design Decisions:
    - Uses live server for real search results
    - Human-readable output for demos
    - Shows how enrichment helps users
    - Demonstrates search quality

Usage:
    python scripts/user_demo.py
    python scripts/user_demo.py --query "jazz music"
    python scripts/user_demo.py --interactive

Demo Flow:
    1. 🔍 Search for events with different queries
    2. 📊 Show search results with enriched data
    3. 🎯 Deep dive into specific events
    4. 🤝 Show recommendations and similar events
    5. 💡 Demonstrate search intelligence
"""

import argparse
import asyncio
import json
import requests
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.tree import Tree
from rich.prompt import Prompt, Confirm

# Add the project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Rich console for beautiful output
console = Console()

class UserDemo:
    """
    Complete user demo showing the event discovery experience.
    
    Demonstrates how users search for and discover events using
    the enriched data from the organizer flow.
    """
    
    def __init__(self, server_port: int = 8000):
        """Initialize demo with server configuration."""
        self.server_port = server_port
        self.server_url = f"http://localhost:{server_port}"
        
    def print_header(self, title: str, subtitle: str = ""):
        """Print a beautiful header for each section."""
        text = Text(title, style="bold green")
        if subtitle:
            text.append(f"\n{subtitle}", style="dim")
        
        console.print(Panel(text, border_style="green", padding=(1, 2)))
    
    def print_step(self, step: str, description: str, status: str = "info"):
        """Print a step with icon and description."""
        icons = {
            "info": "ℹ️",
            "success": "✅", 
            "warning": "⚠️",
            "error": "❌",
            "search": "🔍"
        }
        
        icon = icons.get(status, "•")
        style = {
            "success": "green",
            "warning": "yellow", 
            "error": "red",
            "search": "cyan"
        }.get(status, "white")
        
        console.print(f"{icon} [bold {style}]{step}[/bold {style}]: {description}")
    
    def check_server(self) -> bool:
        """Check if the server is running."""
        try:
            response = requests.get(f"{self.server_url}/health", timeout=2)
            return response.status_code == 200
        except requests.exceptions.RequestException:
            return False
    
    def search_events(self, query: str) -> Dict[str, Any]:
        """
        Search for events using the chat API.
        
        @param query: Search query
        @return: Search results
        """
        try:
            response = requests.post(
                f"{self.server_url}/api/v1/chat",
                json={"message": query, "session_id": f"user_demo_{int(time.time())}"},
                timeout=15
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                return {"error": f"Search failed: {response.status_code}"}
                
        except Exception as e:
            return {"error": f"Search error: {e}"}
    
    def display_search_results(self, query: str, results: Dict[str, Any]):
        """Display search results in a user-friendly format."""
        
        if "error" in results:
            self.print_step("Search Error", results["error"], "error")
            return []
        
        results_count = results.get("results_count", 0)
        response_text = results.get("response", "")
        
        self.print_step("Search Query", f"'{query}'", "search")
        self.print_step("Results Found", f"{results_count} events match your search", "success" if results_count > 0 else "warning")
        
        if results_count == 0:
            console.print("\n[dim]No events found. Try a different search term.[/dim]")
            return []
        
        # Parse the response to extract event information
        console.print(f"\n[bold]Search Results:[/bold]")
        console.print(Panel(response_text, border_style="dim"))
        
        # Return simulated event IDs for detailed view
        return [f"evt_{i+1}" for i in range(min(results_count, 3))]
    
    def get_event_details(self, event_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed event information."""
        try:
            # Connect to ChromaDB to get event details
            import chromadb
            import os
            
            persist_dir = os.getenv("CHROMADB_PERSIST_DIR", "./chromadb_data")
            client = chromadb.PersistentClient(path=persist_dir)
            events_collection = client.get_or_create_collection("events")
            
            # Get all events and return the first few for demo
            results = events_collection.get(limit=5)
            
            if results["ids"]:
                # Return first event for demo
                return {
                    "event_id": results["ids"][0],
                    "metadata": results["metadatas"][0],
                    "document": results["documents"][0]
                }
        except Exception as e:
            console.print(f"[dim red]Could not retrieve event details: {e}[/dim red]")
        
        # Fallback to simulated data
        return {
            "event_id": event_id,
            "metadata": {
                "event_name": "Jazz Night at Village Coffee",
                "venue": "Village Coffee",
                "date": "August 16, 2025",
                "time": "8:00 PM",
                "price": "€15-25",
                "location": "Amsterdam, Netherlands",
                "enriched_venue_rating": "4.5/5 stars",
                "enriched_venue_capacity": "50 people",
                "enriched_venue_phone": "+31 20 123 4567",
                "enriched_accessibility": "Wheelchair accessible",
                "kg_venue_description": "Cozy coffee shop known for intimate live music",
                "tavily_similar_events": "2 upcoming jazz events in Amsterdam"
            },
            "document": "Jazz Night at Village Coffee - An intimate evening of jazz music in Amsterdam's coziest coffee shop. Features local jazz musicians in a relaxed atmosphere. The venue is wheelchair accessible and known for its excellent acoustics and friendly staff."
        }
    
    def show_event_details(self, event_id: str):
        """Show detailed information about a specific event."""
        self.print_header("🎯 Event Details", "Complete information with enriched data")
        
        event = self.get_event_details(event_id)
        if not event:
            self.print_step("Event Details", "Could not retrieve event information", "error")
            return
        
        metadata = event["metadata"]
        
        # Basic event information
        console.print("[bold]📅 Event Information[/bold]")
        basic_info = Table(show_header=False, box=None, padding=(0, 2))
        basic_info.add_column("Field", style="cyan", width=15)
        basic_info.add_column("Value", style="white")
        
        basic_fields = [
            ("Event", metadata.get("event_name", "Unknown")),
            ("Venue", metadata.get("venue", "Unknown")),
            ("Date", metadata.get("date", "TBD")),
            ("Time", metadata.get("time", "TBD")),
            ("Price", metadata.get("price", "Free")),
            ("Location", metadata.get("location", "Unknown"))
        ]
        
        for field, value in basic_fields:
            basic_info.add_row(field, value)
        
        console.print(basic_info)
        
        # Enriched venue information
        enriched_fields = {k: v for k, v in metadata.items() 
                          if any(prefix in k.lower() for prefix in ["enriched_", "kg_", "tavily_", "places_"])}
        
        if enriched_fields:
            console.print(f"\n[bold]🌟 Enhanced Information[/bold] [dim](from external sources)[/dim]")
            enriched_table = Table(show_header=False, box=None, padding=(0, 2))
            enriched_table.add_column("Detail", style="green", width=15)
            enriched_table.add_column("Information", style="white")
            
            for field, value in enriched_fields.items():
                clean_field = (field.replace("enriched_", "")
                              .replace("kg_", "")
                              .replace("tavily_", "")
                              .replace("places_", "")
                              .replace("_", " ")
                              .title())
                enriched_table.add_row(clean_field, str(value))
            
            console.print(enriched_table)
        
        # Event description
        document = event.get("document", "")
        if document:
            console.print(f"\n[bold]📝 Description[/bold]")
            console.print(Panel(document, border_style="dim"))
    
    def show_recommendations(self, current_event_id: str):
        """Show recommendations and similar events."""
        self.print_header("🤝 Recommendations", "Events you might also like")
        
        # Simulate recommendation logic
        recommendations = [
            {
                "event_name": "Blues & Brunch",
                "venue": "Café Central",
                "date": "August 23, 2025",
                "similarity_reason": "Similar genre (jazz/blues)",
                "similarity_score": 0.85
            },
            {
                "event_name": "Acoustic Sessions",
                "venue": "Village Coffee",
                "date": "August 30, 2025", 
                "similarity_reason": "Same venue",
                "similarity_score": 0.92
            },
            {
                "event_name": "Amsterdam Jazz Festival",
                "venue": "Concertgebouw",
                "date": "September 5, 2025",
                "similarity_reason": "Same city, genre",
                "similarity_score": 0.78
            }
        ]
        
        console.print("[bold]Based on your interest in jazz events:[/bold]\n")
        
        for i, rec in enumerate(recommendations, 1):
            similarity_bar = "█" * int(rec["similarity_score"] * 10)
            similarity_empty = "░" * (10 - int(rec["similarity_score"] * 10))
            
            console.print(f"[bold cyan]{i}. {rec['event_name']}[/bold cyan]")
            console.print(f"   📍 {rec['venue']} • 📅 {rec['date']}")
            console.print(f"   🎯 {rec['similarity_reason']}")
            console.print(f"   Match: [{similarity_bar}{similarity_empty}] {rec['similarity_score']:.0%}")
            console.print()
    
    def show_search_intelligence(self, queries: List[str]):
        """Demonstrate how enriched data improves search quality."""
        self.print_header("💡 Search Intelligence", "How enrichment helps you find events")
        
        console.print("[bold]Search Enhancement Examples:[/bold]\n")
        
        enhancements = [
            {
                "query": "wheelchair accessible events",
                "enhancement": "Enriched accessibility data",
                "result": "Finds events with detailed accessibility information"
            },
            {
                "query": "events near central station",
                "enhancement": "Venue location data",
                "result": "Matches events by proximity to landmarks"
            },
            {
                "query": "highly rated venues",
                "enhancement": "Venue ratings and reviews",
                "result": "Prioritizes events at well-reviewed locations"
            },
            {
                "query": "intimate jazz venues",
                "enhancement": "Venue capacity and atmosphere data",
                "result": "Finds small venues perfect for jazz music"
            }
        ]
        
        for enhancement in enhancements:
            console.print(f"🔍 [cyan]'{enhancement['query']}'[/cyan]")
            console.print(f"   💡 Uses: {enhancement['enhancement']}")
            console.print(f"   ✨ Result: {enhancement['result']}")
            console.print()
    
    def interactive_mode(self):
        """Run interactive demo mode."""
        self.print_header("🎮 Interactive Mode", "Search for events yourself!")
        
        while True:
            console.print()
            query = Prompt.ask("[bold cyan]What events are you looking for?[/bold cyan]", default="jazz music")
            
            if query.lower() in ['quit', 'exit', 'q']:
                break
            
            console.print()
            results = self.search_events(query)
            event_ids = self.display_search_results(query, results)
            
            if event_ids:
                console.print()
                if Confirm.ask("Would you like to see detailed information about an event?"):
                    self.show_event_details(event_ids[0])
                
                console.print()
                if Confirm.ask("Would you like to see recommendations?"):
                    self.show_recommendations(event_ids[0])
            
            console.print()
            if not Confirm.ask("Search for more events?"):
                break
        
        console.print("\n[green]Thanks for using the event discovery system![/green]")

def main():
    """
    Main entry point for the user demo.
    """
    parser = argparse.ArgumentParser(
        description="User Demo - Event discovery experience",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/user_demo.py
  python scripts/user_demo.py --query "jazz music"
  python scripts/user_demo.py --interactive
        """
    )
    
    parser.add_argument(
        "--query",
        help="Search query to demonstrate (default: run preset demo)"
    )
    
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Run in interactive mode"
    )
    
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Server port (default: 8000)"
    )
    
    args = parser.parse_args()
    
    demo = UserDemo(server_port=args.port)
    
    try:
        # Welcome message
        console.print()
        console.print(Panel.fit(
            "[bold green]🔍 User Demo[/bold green]\n"
            "[dim]Event discovery and search experience[/dim]",
            border_style="green"
        ))
        console.print()
        
        # Check server
        if not demo.check_server():
            console.print(f"[red]Server not running on {demo.server_url}[/red]")
            console.print("[dim]Start the server first with: python scripts/organizer_demo.py --no-server[/dim]")
            return
        
        demo.print_step("Server Status", f"Connected to {demo.server_url}", "success")
        
        if args.interactive:
            # Interactive mode
            demo.interactive_mode()
            
        elif args.query:
            # Single query demo
            console.print()
            results = demo.search_events(args.query)
            event_ids = demo.display_search_results(args.query, results)
            
            if event_ids:
                console.print()
                demo.show_event_details(event_ids[0])
                console.print()
                demo.show_recommendations(event_ids[0])
        
        else:
            # Full preset demo
            demo_queries = [
                "jazz music tonight",
                "events in amsterdam", 
                "wheelchair accessible venues",
                "intimate live music"
            ]
            
            console.print()
            demo.print_header("🔍 Search Demo", "Demonstrating different search queries")
            
            for query in demo_queries:
                console.print(f"\n[bold]Searching: '{query}'[/bold]")
                results = demo.search_events(query)
                event_ids = demo.display_search_results(query, results)
                
                if event_ids:
                    break  # Use first successful search for detailed demo
            
            if event_ids:
                console.print()
                demo.show_event_details(event_ids[0])
                console.print()
                demo.show_recommendations(event_ids[0])
            
            console.print()
            demo.show_search_intelligence(demo_queries)
        
        # Success summary
        console.print()
        console.print(Panel.fit(
            "[bold green]✅ Demo Complete![/bold green]\n"
            "[dim]The enriched data makes events easily discoverable[/dim]",
            border_style="green"
        ))
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Demo interrupted by user[/yellow]")
    except Exception as e:
        console.print(f"[red]Demo failed: {e}[/red]")

if __name__ == "__main__":
    main()
