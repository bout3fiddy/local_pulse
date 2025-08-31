"""
Conversational CLI interface for De Onderbuik v2.
Interactive chat-like experience for event intelligence.
"""

import asyncio
import readline
import glob
import os
import json
from pathlib import Path
from typing import Optional, Dict, Any, List

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.prompt import Prompt, Confirm
    from rich.text import Text
    from rich.table import Table
    from rich import box
    from rich.markdown import Markdown
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

from sdk.python_client import DeOnderbuikClient, APIConfig, DeOnderbuikAPIError


class TabCompleter:
    """Custom tab completer for CLI commands and file paths."""
    
    def __init__(self):
        self.commands = [
            'analyze', 'help', 'quit', 'exit', 'bye', 'goodbye', 
            'settings', 'history', 'cost', 'health', 'clear'
        ]
        self.image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp'}
    
    def complete(self, text: str, state: int) -> Optional[str]:
        """Tab completion function for readline."""
        try:
            # Get the current line
            line = readline.get_line_buffer()
            
            # Split into words
            words = line.split()
            
            # If we're at the beginning or completing a command
            if not words or (len(words) == 1 and not line.endswith(' ')):
                return self._complete_command(text, state)
            
            # If we're completing after 'analyze' command
            if len(words) >= 1 and words[0].lower() in ['analyze', 'analyse']:
                return self._complete_file_path(text, state)
            
            # Default: try file path completion
            return self._complete_file_path(text, state)
            
        except Exception:
            # Fallback to prevent crashes
            return None
    
    def _complete_command(self, text: str, state: int) -> Optional[str]:
        """Complete CLI commands."""
        matches = [cmd for cmd in self.commands if cmd.startswith(text.lower())]
        try:
            return matches[state]
        except IndexError:
            return None
    
    def _complete_file_path(self, text: str, state: int) -> Optional[str]:
        """Complete file paths, prioritizing image files."""
        try:
            # Handle empty text
            if not text:
                text = './'
            
            # Expand user home directory
            text = os.path.expanduser(text)
            
            # Get directory and filename parts
            if text.endswith('/') or os.path.isdir(text):
                directory = text
                filename_part = ''
            else:
                directory = os.path.dirname(text) or './'
                filename_part = os.path.basename(text)
            
            # Ensure directory ends with /
            if not directory.endswith('/'):
                directory += '/'
            
            # Get all matching files and directories
            try:
                all_items = []
                
                # Add directories first
                for item in os.listdir(directory):
                    item_path = os.path.join(directory, item)
                    if os.path.isdir(item_path) and item.startswith(filename_part):
                        all_items.append(item + '/')
                
                # Add image files (prioritized)
                image_files = []
                other_files = []
                
                for item in os.listdir(directory):
                    if item.startswith(filename_part):
                        item_path = os.path.join(directory, item)
                        if os.path.isfile(item_path):
                            _, ext = os.path.splitext(item.lower())
                            if ext in self.image_extensions:
                                image_files.append(item)
                            else:
                                other_files.append(item)
                
                # Combine: directories, then image files, then other files
                all_matches = all_items + sorted(image_files) + sorted(other_files)
                
                # Filter matches
                matches = []
                for match in all_matches:
                    if directory == './':
                        full_path = match
                    else:
                        full_path = directory + match
                    matches.append(full_path)
                
                return matches[state] if state < len(matches) else None
                
            except (OSError, PermissionError):
                return None
                
        except Exception:
            return None


class ConversationalCLI:
    """Interactive conversational CLI for De Onderbuik v2."""
    
    def __init__(self, api_url: str = "http://localhost:8000", api_key: Optional[str] = None):
        self.config = APIConfig(base_url=api_url, api_key=api_key)
        self.client = DeOnderbuikClient(self.config)
        self.console = Console() if RICH_AVAILABLE else None
        self.session_active = True
        
        # Initialize tab completion
        self.completer = TabCompleter()
        self._setup_readline()
        
        # Conversation context
        self.conversation_history = []
        self.last_results = None
        self.user_preferences = {
            "default_limit": 5,
            "show_costs": False,
            "enrichment_level": "standard",
            "debug_mode": False  # Disable debug mode for normal operation
        }
    
    def _setup_readline(self):
        """Setup readline with tab completion."""
        try:
            # Set up tab completion
            readline.set_completer(self.completer.complete)
            readline.parse_and_bind("tab: complete")
            
            # Enable history
            readline.set_history_length(1000)
            
            # Try to load history file
            history_file = os.path.expanduser("~/.de_onderbuik_history")
            try:
                readline.read_history_file(history_file)
            except FileNotFoundError:
                pass  # No history file yet, that's fine
                
            # Set delimiters for word completion
            readline.set_completer_delims(' \t\n`!@#$%^&*()=+[{]}\\|;:\'",<>?')
            
        except Exception:
            # If readline setup fails, continue without tab completion
            pass
    
    def _save_history(self):
        """Save command history to file."""
        try:
            history_file = os.path.expanduser("~/.de_onderbuik_history")
            readline.write_history_file(history_file)
        except Exception:
            pass  # Ignore history save errors
    
    def _display_processing_logs(self, result):
        """Display detailed processing logs in a scrollable panel."""
        if not RICH_AVAILABLE:
            return
            
        # Extract logs from the result
        logs = []
        error_logs = []
        
        if isinstance(result, dict):
            # Add basic processing info
            data = result.get('data', {})
            if data.get('is_duplicate') or data.get('processing_skipped'):
                logs.append("🔄 Duplicate detected: CACHED RESULT")
                logs.append("💾 No processing cost - using stored data")
            elif result.get('success'):
                logs.append("✅ Image processing: SUCCESS")
            else:
                logs.append("❌ Image processing: FAILED")
                
            # Add timing and technical info
            if 'processing_time_ms' in result:
                logs.append(f"⏱️ Processing time: {result['processing_time_ms']:.1f}ms")
                
            # Add service usage (without costs)
            if 'cost_breakdown' in result:
                breakdown = result['cost_breakdown']
                logs.append("🔧 Services used:")
                for service in breakdown.keys():
                    logs.append(f"  • {service.title()}")
            
            # Add metadata info
            if 'metadata' in result:
                metadata = result['metadata']
                if 'image_format' in metadata:
                    logs.append(f"🖼️ Image format: {metadata['image_format']}")
                if 'file_size' in metadata:
                    size_kb = metadata['file_size'] / 1024
                    logs.append(f"📏 File size: {size_kb:.1f}KB")
                    
            # Look for actual processing logs
            if 'event_data' in data:
                event_data = data['event_data']
                if 'raw_response' in event_data:
                    logs.append("🤖 AI Response received")
                if 'confidence' in event_data:
                    conf = event_data['confidence']
                    logs.append(f"🎯 AI Confidence: {conf:.1%}")
            
            # Extract error logs
            if 'error' in result and result['error']:
                error_logs.append(f"❌ Main error: {result['error']}")
            if 'errors' in result:
                for error in result['errors']:
                    error_logs.append(f"❌ {error}")
            if 'data' in result and isinstance(result['data'], dict):
                if 'error' in result['data']:
                    error_logs.append(f"❌ Data error: {result['data']['error']}")
                if 'event_data' in result['data'] and 'error' in result['data']['event_data']:
                    error_logs.append(f"❌ Event extraction error: {result['data']['event_data']['error']}")
            
            # Look for various other log fields
            if 'logs' in result:
                logs.extend(result['logs'])
            elif 'processing_logs' in result:
                logs.extend(result['processing_logs'])
            elif 'debug_info' in result:
                logs.append(str(result['debug_info']))
        
        # Display processing logs panel
        if logs:
            log_content = "\n".join(logs)
            if len(log_content) > 800:  # Truncate very long logs
                log_content = log_content[:800] + "\n... (truncated)"
                
            panel = Panel(
                log_content,
                title="🔍 Processing Logs",
                border_style="dim",
                expand=False,
                height=min(12, len(logs) + 2)  # Max 12 lines
            )
            self.console.print(panel)
        
        # Display error logs panel (separate)
        if error_logs:
            error_content = "\n".join(error_logs)
            if len(error_content) > 600:  # Truncate very long errors
                error_content = error_content[:600] + "\n... (truncated)"
                
            error_panel = Panel(
                error_content,
                title="🚨 Error Logs",
                border_style="red",
                expand=False,
                height=min(8, len(error_logs) + 2)  # Max 8 lines for errors
            )
            self.console.print(error_panel)
    
    def _display_debug_response(self, result):
        """Display full API response structure for debugging."""
        if not RICH_AVAILABLE:
            return
            
        try:
            import json
            # Pretty print the full response
            response_json = json.dumps(result, indent=2, default=str)
            
            # Truncate if too long
            if len(response_json) > 1500:
                response_json = response_json[:1500] + "\n... (truncated)"
            
            debug_panel = Panel(
                response_json,
                title="🐛 Debug: Full API Response",
                border_style="yellow",
                expand=False,
                height=min(20, len(response_json.split('\n')) + 2)
            )
            self.console.print(debug_panel)
        except Exception as e:
            # Fallback if JSON serialization fails
            debug_panel = Panel(
                f"Debug info: {str(result)}\nSerialization error: {str(e)}",
                title="🐛 Debug: Raw Response",
                border_style="yellow"
            )
            self.console.print(debug_panel)
    
    async def start_conversation(self):
        """Start the conversational interface."""
        await self.client._ensure_session()
        
        try:
            self._show_welcome()
            
            while self.session_active:
                await self._handle_user_input()
                
        except KeyboardInterrupt:
            self._show_goodbye()
        except Exception as e:
            if RICH_AVAILABLE:
                self.console.print(f"❌ Unexpected error: {str(e)}", style="bold red")
            else:
                print(f"❌ Unexpected error: {str(e)}")
        finally:
            await self.client.close()
    
    def _show_welcome(self):
        """Display welcome message."""
        if RICH_AVAILABLE:
            welcome_text = """
# 🚀 Welcome to De Onderbuik v2 Interactive CLI!

I'm your **event intelligence assistant**. I can help you:

- 🖼️ **Analyze event posters** - Just tell me the path to an image
- 🔍 **Find events** - Ask me natural language questions  
- 📊 **Monitor costs** - Check API usage and costs
- 🏥 **System status** - Check health and performance

## How to interact with me:

**For images:** `analyze /path/to/poster.jpg` *(Use Tab for file completion!)*
**For queries:** Just ask naturally like `"Electronic music this weekend in Amsterdam"`
**For help:** Type `help` or `?` *(Tab completes commands)*
**To quit:** Type `quit`, `exit`, or press Ctrl+C

💡 **Pro tip:** Press Tab to autocomplete commands and file paths!

Let's start! What would you like to know about events? 🎉
            """
            
            self.console.print(Panel(
                Markdown(welcome_text),
                title="🎯 Event Intelligence Assistant",
                border_style="blue"
            ))
        else:
            print("""
🚀 Welcome to De Onderbuik v2 Interactive CLI!

I can help you:
- Analyze event posters (type: analyze /path/to/image.jpg) - Use Tab for file completion!
- Find events (ask naturally: "Electronic music in Amsterdam")  
- Check system status (type: health) - Tab completes commands
- Monitor costs (type: costs)

💡 Pro tip: Press Tab to autocomplete commands and file paths!
Type 'help' for more options or 'quit' to exit.
            """)
    
    async def _handle_user_input(self):
        """Handle user input and respond appropriately."""
        try:
            # Get user input with tab completion
            if RICH_AVAILABLE:
                # Use readline for tab completion, but with rich styling
                self.console.print("\n[bold cyan]You[/bold cyan]", end="")
                user_input = input(" (): ").strip()
            else:
                user_input = input("\nYou (): ").strip()
            
            if not user_input:
                return
            
            # Add to conversation history
            self.conversation_history.append({
                "type": "user",
                "content": user_input,
                "timestamp": asyncio.get_event_loop().time()
            })
            
            # Parse and handle input
            await self._process_user_input(user_input)
            
        except KeyboardInterrupt:
            self.session_active = False
        except EOFError:
            self.session_active = False
    
    async def _process_user_input(self, user_input: str):
        """Process user input and determine appropriate action."""
        input_lower = user_input.lower().strip()
        
        # Handle special commands
        if input_lower in ['quit', 'exit', 'bye', 'goodbye']:
            self.session_active = False
            self._show_goodbye()
            return
        
        elif input_lower in ['help', '?', 'commands']:
            self._show_help()
            return
        
        elif input_lower in ['health', 'status']:
            await self._handle_health_check()
            return
        
        elif input_lower in ['costs', 'analytics', 'cost']:
            await self._handle_cost_analytics()
            return
        
        elif input_lower.startswith('analyze '):
            image_path = user_input[8:].strip()
            await self._handle_image_analysis(image_path)
            return
        
        elif input_lower in ['settings', 'preferences', 'config']:
            await self._handle_settings()
            return
        
        elif input_lower in ['history', 'previous', 'last']:
            self._show_conversation_history()
            return
        
        # Default: treat as event query
        await self._handle_event_query(user_input)
    
    async def _handle_event_query(self, query: str):
        """Handle natural language event query."""
        if RICH_AVAILABLE:
            self.console.print(f"🔍 [dim]Searching for:[/dim] {query}")
        else:
            print(f"🔍 Searching for: {query}")
        
        try:
            result = await self.client.query_events(
                query=query,
                limit=self.user_preferences["default_limit"],
                include_metadata=True
            )
            
            self._display_query_response(result, query)
            
            # Add to conversation history
            self.conversation_history.append({
                "type": "assistant",
                "content": f"Found {len(result.get('data', {}).get('results', []))} events for: {query}",
                "timestamp": asyncio.get_event_loop().time(),
                "data": result
            })
            
            self.last_results = result
            
            # Ask follow-up questions
            await self._suggest_follow_ups(result)
            
        except DeOnderbuikAPIError as e:
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Sorry, I couldn't search for events:[/red] {str(e)}")
            else:
                print(f"❌ Sorry, I couldn't search for events: {str(e)}")
    
    async def _handle_image_analysis(self, image_path: str):
        """Handle image analysis request."""
        if not image_path:
            if RICH_AVAILABLE:
                self.console.print("❌ [red]Please provide an image path.[/red] Example: analyze /path/to/poster.jpg")
            else:
                print("❌ Please provide an image path. Example: analyze /path/to/poster.jpg")
            return
        
        # Check if file exists
        image_file = Path(image_path)
        if not image_file.exists():
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Image file not found:[/red] {image_path}")
            else:
                print(f"❌ Image file not found: {image_path}")
            return
        
        if RICH_AVAILABLE:
            self.console.print(f"🖼️ [dim]Analyzing image:[/dim] {image_file.name}")
        else:
            print(f"🖼️ Analyzing image: {image_file.name}")
        
        try:
            # Show processing status
            if RICH_AVAILABLE:
                with self.console.status("[bold blue]🤖 Processing image with AI...") as status:
                    result = await self.client.process_image(
                        image_path=image_path,
                        enrichment_level=self.user_preferences["enrichment_level"],
                        return_format="full"
                    )
            else:
                result = await self.client.process_image(
                    image_path=image_path,
                    enrichment_level=self.user_preferences["enrichment_level"],
                    return_format="full"
                )
            
            # Display detailed processing logs
            self._display_processing_logs(result)
            
            # Debug: Show full response structure if there are issues
            if self.user_preferences.get("debug_mode", False) or not result.get('success'):
                self._display_debug_response(result)
            
            # Display the main result
            self._display_image_response(result, image_file.name)
            
            # Add to conversation history
            self.conversation_history.append({
                "type": "assistant", 
                "content": f"Analyzed image: {image_file.name}",
                "timestamp": asyncio.get_event_loop().time(),
                "data": result
            })
            
            self.last_results = result
            
        except DeOnderbuikAPIError as e:
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Sorry, I couldn't analyze that image:[/red] {str(e)}")
            else:
                print(f"❌ Sorry, I couldn't analyze that image: {str(e)}")
        except Exception as e:
            # Catch any other errors and display them with full details
            import traceback
            error_details = traceback.format_exc()
            
            if RICH_AVAILABLE:
                # Show the error in the error panel
                error_panel = Panel(
                    f"❌ Unexpected error: {str(e)}\n\nFull traceback:\n{error_details}",
                    title="🚨 CLI Error Details",
                    border_style="red",
                    expand=False,
                    height=min(15, len(error_details.split('\n')) + 3)
                )
                self.console.print(error_panel)
            else:
                print(f"❌ Unexpected error: {str(e)}")
                print(f"Full details:\n{error_details}")
    
    async def _handle_health_check(self):
        """Handle health check request."""
        if RICH_AVAILABLE:
            self.console.print("🏥 [dim]Checking API health...[/dim]")
        else:
            print("🏥 Checking API health...")
        
        try:
            health_data = await self.client.get_health()
            
            if RICH_AVAILABLE:
                status = health_data.get('status', 'unknown')
                status_color = {
                    'healthy': 'green',
                    'degraded': 'yellow',
                    'unhealthy': 'red'
                }.get(status, 'white')
                
                self.console.print(f"✅ API Status: [{status_color}]{status.upper()}[/{status_color}]")
                
                # Show services
                services = health_data.get('services', {})
                if services:
                    for service, service_status in services.items():
                        emoji = '🟢' if service_status == 'healthy' else '🟡' if service_status == 'degraded' else '🔴'
                        self.console.print(f"   {emoji} {service.title()}: {service_status}")
            else:
                print(f"✅ API Status: {health_data.get('status', 'unknown').upper()}")
                
        except DeOnderbuikAPIError as e:
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Health check failed:[/red] {str(e)}")
            else:
                print(f"❌ Health check failed: {str(e)}")
    
    async def _handle_cost_analytics(self):
        """Handle cost analytics request."""
        if RICH_AVAILABLE:
            self.console.print("💰 [dim]Getting cost analytics...[/dim]")
        else:
            print("💰 Getting cost analytics...")
        
        try:
            analytics = await self.client.get_cost_analytics(hours=24)
            
            if analytics.get('success'):
                data = analytics.get('data', {})
                cost_data = data.get('analytics', {})
                
                total_cost = cost_data.get('total_cost_usd', 0)
                request_count = cost_data.get('request_count', 0)
                
                if RICH_AVAILABLE:
                    self.console.print(f"💰 Last 24h: [green]${total_cost:.4f}[/green] across [cyan]{request_count}[/cyan] requests")
                    
                    # Show service breakdown
                    service_breakdown = cost_data.get('service_breakdown', {})
                    if service_breakdown:
                        for service, cost in sorted(service_breakdown.items(), key=lambda x: x[1], reverse=True):
                            percentage = (cost / total_cost * 100) if total_cost > 0 else 0
                            self.console.print(f"   • {service}: [yellow]${cost:.4f}[/yellow] ({percentage:.1f}%)")
                else:
                    print(f"💰 Last 24h: ${total_cost:.4f} across {request_count} requests")
            else:
                if RICH_AVAILABLE:
                    self.console.print(f"❌ [red]Cost analytics unavailable[/red]")
                else:
                    print("❌ Cost analytics unavailable")
                
        except DeOnderbuikAPIError as e:
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Cost analytics failed:[/red] {str(e)}")
            else:
                print(f"❌ Cost analytics failed: {str(e)}")
    
    async def _handle_settings(self):
        """Handle settings/preferences configuration."""
        if RICH_AVAILABLE:
            self.console.print("\n⚙️ [bold]Current Settings:[/bold]")
            self.console.print(f"   • Default result limit: [cyan]{self.user_preferences['default_limit']}[/cyan]")
            self.console.print(f"   • Show costs: [cyan]{self.user_preferences['show_costs']}[/cyan]")
            self.console.print(f"   • Enrichment level: [cyan]{self.user_preferences['enrichment_level']}[/cyan]")
            
            # Ask if they want to change settings
            if Confirm.ask("\nWould you like to change any settings?"):
                await self._configure_settings()
        else:
            print("\n⚙️ Current Settings:")
            print(f"   • Default result limit: {self.user_preferences['default_limit']}")
            print(f"   • Show costs: {self.user_preferences['show_costs']}")
            print(f"   • Enrichment level: {self.user_preferences['enrichment_level']}")
    
    async def _configure_settings(self):
        """Configure user settings interactively."""
        if RICH_AVAILABLE:
            # Default limit
            new_limit = Prompt.ask(
                "Default number of results to show",
                default=str(self.user_preferences['default_limit']),
                show_default=True
            )
            try:
                self.user_preferences['default_limit'] = max(1, min(int(new_limit), 20))
            except ValueError:
                pass
            
            # Show costs
            self.user_preferences['show_costs'] = Confirm.ask(
                "Show cost information by default?",
                default=self.user_preferences['show_costs']
            )
            
            # Enrichment level
            enrichment = Prompt.ask(
                "Default enrichment level",
                choices=["basic", "standard", "comprehensive"],
                default=self.user_preferences['enrichment_level']
            )
            self.user_preferences['enrichment_level'] = enrichment
            
            self.console.print("✅ [green]Settings updated![/green]")
    
    def _show_help(self):
        """Show help information."""
        if RICH_AVAILABLE:
            help_text = """
# 🆘 Help - How to Use the Conversational CLI

## 🔍 **Event Queries** (Just ask naturally!)
- `"Electronic music events in Amsterdam"`
- `"What's happening this weekend?"`
- `"Jazz concerts under €30"`
- `"Events at Paradiso"`
- `"What's the Spotify of Martin Garrix?"`

## 🖼️ **Image Analysis**
- `analyze /path/to/poster.jpg`
- `analyze ~/Downloads/event_poster.png`

## 🛠️ **Commands**
- `health` - Check API status
- `costs` - View cost analytics  
- `settings` - Configure preferences
- `history` - Show conversation history
- `help` or `?` - Show this help
- `quit` or `exit` - Exit the CLI

## 💡 **Tips**
- Be specific about location, date, or price in queries
- I understand both Dutch and English
- Ask follow-up questions about results
- Use `analyze` command for poster images

## 🎯 **Examples**
```
You: Electronic music this weekend under €25
Assistant: [Shows events with table]

You: Tell me more about the first event
Assistant: [Shows detailed event information]

You: analyze ~/poster.jpg
Assistant: [Extracts event details from image]
```

What would you like to try? 🤔
            """
            
            self.console.print(Panel(Markdown(help_text), border_style="yellow"))
        else:
            print("""
🆘 Help - Conversational CLI Commands:

Event Queries (ask naturally):
  "Electronic music events in Amsterdam"
  "What's happening this weekend?"
  "Jazz concerts under €30"

Image Analysis:
  analyze /path/to/poster.jpg

Commands:
  health - Check API status
  costs - View cost analytics
  settings - Configure preferences  
  help - Show this help
  quit - Exit

Examples:
  You: Electronic music this weekend
  You: analyze ~/poster.jpg
  You: health
            """)
    
    def _display_query_response(self, result: Dict[str, Any], original_query: str):
        """Display query results in conversational format."""
        if not result.get('success'):
            error = result.get('error', 'Unknown error')
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Sorry, I couldn't find events for that query.[/red]\n   Error: {error}")
            else:
                print(f"❌ Sorry, I couldn't find events for that query.\n   Error: {error}")
            return
        
        data = result.get('data', {})
        results = data.get('results', [])
        
        if not results:
            if RICH_AVAILABLE:
                self.console.print(f"🔍 [yellow]I couldn't find any events for:[/yellow] [italic]{original_query}[/italic]")
                self.console.print("\n💡 [dim]Try being more specific about location, date, or type of event.[/dim]")
            else:
                print(f"🔍 I couldn't find any events for: {original_query}")
                print("💡 Try being more specific about location, date, or type of event.")
            return
        
        # Show results conversationally
        if RICH_AVAILABLE:
            self.console.print(f"🎉 [green]Found {len(results)} events for:[/green] [italic]{original_query}[/italic]\n")
            
            # Create results table
            table = Table(show_header=True, header_style="bold cyan", box=box.SIMPLE)
            table.add_column("#", style="dim", width=3)
            table.add_column("Event", style="white", width=30)
            table.add_column("Date", style="blue", width=12)
            table.add_column("Venue", style="green", width=20)
            table.add_column("Price", style="yellow", width=8)
            
            for i, event in enumerate(results, 1):
                price = event.get('price', {})
                price_str = f"{price.get('currency', '')} {price.get('amount', 'N/A')}" if price.get('amount') else 'N/A'
                
                table.add_row(
                    str(i),
                    event.get('event_name', 'N/A')[:30],
                    event.get('date', 'N/A')[:12],
                    event.get('venue', {}).get('name', 'N/A')[:20],
                    price_str
                )
            
            self.console.print(table)
            
            # Show costs if enabled
            if self.user_preferences['show_costs']:
                cost_breakdown = result.get('cost_breakdown', {})
                if cost_breakdown:
                    total_cost = sum(cost_breakdown.values())
                    self.console.print(f"\n💰 [dim]Query cost: ${total_cost:.4f}[/dim]")
        else:
            print(f"🎉 Found {len(results)} events for: {original_query}\n")
            
            for i, event in enumerate(results, 1):
                print(f"  {i}. {event.get('event_name', 'N/A')}")
                print(f"     📅 {event.get('date', 'N/A')}")
                print(f"     📍 {event.get('venue', {}).get('name', 'N/A')}")
                
                price = event.get('price', {})
                if price.get('amount'):
                    print(f"     💰 {price.get('currency', '')} {price.get('amount')}")
    
    def _display_image_response(self, result: Dict[str, Any], filename: str):
        """Display image analysis results in conversational format."""
        if not result.get('success'):
            error = result.get('error', 'Unknown error')
            if RICH_AVAILABLE:
                self.console.print(f"❌ [red]Sorry, I couldn't analyze that image.[/red]\n   Error: {error}")
            else:
                print(f"❌ Sorry, I couldn't analyze that image.\n   Error: {error}")
            return
        
        data = result.get('data', {})
        
        if data.get('is_duplicate') or data.get('processing_skipped'):
            if RICH_AVAILABLE:
                self.console.print(f"🔄 [yellow]I've seen this poster before![/yellow] Here are the cached details:")
                self.console.print(f"💾 [dim]Retrieved from cache - no additional processing cost[/dim]")
            else:
                print("🔄 I've seen this poster before! Here are the cached details:")
                print("💾 Retrieved from cache - no additional processing cost")
        
        # Try different possible response structures
        extracted = data.get('extracted_data', {})
        if not extracted and 'event_data' in data:
            # Handle nested structure: data.event_data.extracted_data
            event_data = data.get('event_data', {})
            extracted = event_data.get('extracted_data', {})
        if not extracted and 'cached_data' in data:
            # Handle cached/duplicate data
            cached_data = data.get('cached_data', {})
            extracted = cached_data.get('event_data', {}).get('extracted_data', {}) or cached_data
        
        # Handle case where extracted might be a string, dict, or None
        if extracted is None:
            extracted = {}
        elif isinstance(extracted, str):
            # If it's a string, it might be raw JSON or text
            try:
                extracted = json.loads(extracted)
            except:
                extracted = {"event_name": "Extracted Event", "raw_response": extracted}
        elif not isinstance(extracted, dict):
            extracted = {"event_name": "Extracted Event", "raw_data": str(extracted)}
        
        if not extracted or not extracted.get('event_name'):
            if RICH_AVAILABLE:
                self.console.print("🤔 [yellow]I couldn't extract clear event information from this image.[/yellow]")
                self.console.print("💡 [dim]Try a clearer poster image or ask me a text question instead.[/dim]")
            else:
                print("🤔 I couldn't extract clear event information from this image.")
                print("💡 Try a clearer poster image or ask me a text question instead.")
            return
        
        # Display event details conversationally
        if RICH_AVAILABLE:
            self.console.print(f"🎉 [green]Here's the processed event:[/green]\n")
            
            # Event details
            event_info = []
            event_info.append(f"🎵 [bold]{extracted.get('event_name', 'Unknown Event')}[/bold]")
            
            if extracted.get('date'):
                event_info.append(f"📅 {extracted.get('date')}")
            
            venue = extracted.get('venue', {})
            if isinstance(venue, str):
                # Venue is a string, not a dict
                event_info.append(f"📍 {venue}")
            elif isinstance(venue, dict) and venue.get('name'):
                venue_text = f"📍 {venue['name']}"
                if venue.get('address'):
                    venue_text += f", {venue['address']}"
                event_info.append(venue_text)
            elif extracted.get('location'):
                # Use location field as fallback
                event_info.append(f"📍 {extracted.get('location')}")
            
            # Artists
            artists = extracted.get('artists', [])
            if artists:
                if isinstance(artists, list):
                    artist_names = [str(a) for a in artists if a]  # Handle mixed types
                    if artist_names:
                        event_info.append(f"🎤 {', '.join(artist_names)}")
                elif isinstance(artists, str):
                    event_info.append(f"🎤 {artists}")
            
            # Fallback to entities if artists not found
            if not artists:
                entities = extracted.get('entities', [])
                if isinstance(entities, list):
                    performers = [e.get('name', str(e)) for e in entities if isinstance(e, dict) and e.get('type') == 'PERSON']
                    if performers:
                        event_info.append(f"🎤 {', '.join(performers)}")
            
            # Price
            price = extracted.get('price')
            if price:
                if isinstance(price, str):
                    event_info.append(f"🎫 {price}")
                elif isinstance(price, dict) and price.get('amount'):
                    event_info.append(f"🎫 {price.get('currency', '')} {price['amount']}")
                elif isinstance(price, (int, float)):
                    event_info.append(f"🎫 €{price}")
            
            # Confidence
            confidence = extracted.get('confidence', 0)
            if confidence > 0:
                emoji = "🟢" if confidence > 0.8 else "🟡" if confidence > 0.6 else "🟠"
                event_info.append(f"{emoji} Confidence: {confidence:.0%}")
            
            for info in event_info:
                self.console.print(f"   {info}")
            
            # Show enrichment if available
            enrichment = data.get('enrichment', {})
            if enrichment:
                self.console.print("\n🔍 [dim]Additional info found:[/dim]")
                if enrichment.get('spotify_ids'):
                    self.console.print("   🎵 Spotify links available")
                if enrichment.get('instagram_handles'):
                    handles = enrichment['instagram_handles'][:2]
                    self.console.print(f"   📱 Instagram: {', '.join(handles)}")
        else:
            print(f"🎉 Here's the processed event:")
            print(f"   Event: {extracted.get('event_name', 'Unknown')}")
            print(f"   Date: {extracted.get('date', 'N/A')}")
            venue = extracted.get('venue', {})
            if isinstance(venue, str):
                print(f"   Venue: {venue}")
            elif isinstance(venue, dict):
                print(f"   Venue: {venue.get('name', 'N/A')}")
            elif extracted.get('location'):
                print(f"   Location: {extracted.get('location')}")
    
    async def _suggest_follow_ups(self, result: Dict[str, Any]):
        """Suggest follow-up questions based on results."""
        if not result.get('success'):
            return
        
        results = result.get('data', {}).get('results', [])
        
        if not results:
            if RICH_AVAILABLE:
                self.console.print("\n💡 [dim]Try asking:[/dim]")
                self.console.print("   • [cyan]\"Electronic music this weekend\"[/cyan]")
                self.console.print("   • [cyan]\"Events under €30 in Amsterdam\"[/cyan]")
                self.console.print("   • [cyan]\"What's happening at Paradiso?\"[/cyan]")
            return
        
        if len(results) > 3:
            if RICH_AVAILABLE:
                self.console.print(f"\n💡 [dim]That's quite a few events! Try:[/dim]")
                self.console.print("   • [cyan]Being more specific about date or price[/cyan]")
                self.console.print("   • [cyan]\"Tell me about the first event\"[/cyan]")
                self.console.print("   • [cyan]\"Show me only weekend events\"[/cyan]")
        elif len(results) == 1:
            event_name = results[0].get('event_name', 'that event')
            if RICH_AVAILABLE:
                self.console.print(f"\n💡 [dim]Want to know more? Try:[/dim]")
                self.console.print(f"   • [cyan]\"Tell me more about {event_name}\"[/cyan]")
                self.console.print(f"   • [cyan]\"Find similar events\"[/cyan]")
                self.console.print(f"   • [cyan]\"What else is happening that day?\"[/cyan]")
    
    def _show_conversation_history(self):
        """Show conversation history."""
        if not self.conversation_history:
            if RICH_AVAILABLE:
                self.console.print("📝 [dim]No conversation history yet.[/dim]")
            else:
                print("📝 No conversation history yet.")
            return
        
        if RICH_AVAILABLE:
            self.console.print(f"\n📝 [bold]Conversation History[/bold] ({len(self.conversation_history)} messages):\n")
            
            for i, msg in enumerate(self.conversation_history[-10:], 1):  # Show last 10
                if msg['type'] == 'user':
                    self.console.print(f"   {i}. [cyan]You:[/cyan] {msg['content']}")
                else:
                    self.console.print(f"   {i}. [green]Assistant:[/green] {msg['content']}")
        else:
            print(f"\n📝 Conversation History ({len(self.conversation_history)} messages):")
            
            for i, msg in enumerate(self.conversation_history[-10:], 1):
                print(f"   {i}. {msg['type'].title()}: {msg['content']}")
    
    def _show_goodbye(self):
        """Display goodbye message."""
        # Save command history before exiting
        self._save_history()
        
        if RICH_AVAILABLE:
            goodbye_text = Text()
            goodbye_text.append("👋 Thanks for using De Onderbuik v2!", style="bold blue")
            goodbye_text.append("\n🎉 Hope you found some great events!", style="green")
            
            if self.conversation_history:
                goodbye_text.append(f"\n📊 We processed {len(self.conversation_history)} messages in this session.", style="dim")
            
            self.console.print(Panel(goodbye_text, title="Goodbye!", border_style="blue"))
        else:
            print("\n👋 Thanks for using De Onderbuik v2!")
            print("🎉 Hope you found some great events!")


# CLI command to start conversational mode
import click

@click.command()
@click.option('--api-url', default='http://localhost:8000', help='API base URL')
@click.option('--api-key', help='API key for authentication')
def chat(api_url, api_key):
    """💬 Start interactive conversational mode."""
    
    async def run_chat():
        cli_instance = ConversationalCLI(api_url, api_key)
        await cli_instance.start_conversation()
    
    try:
        asyncio.run(run_chat())
    except KeyboardInterrupt:
        if RICH_AVAILABLE:
            Console().print("\n👋 Goodbye!", style="bold blue")
        else:
            print("\n👋 Goodbye!")


if __name__ == '__main__':
    chat()
