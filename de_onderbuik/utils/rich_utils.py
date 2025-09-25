"""
Rich Utilities - Centralized Rich Formatting and Display Components

Purpose:
    Centralized utility module for Rich-based formatting, panels, tables, and display
    components. Provides reusable formatting functions for CLI tools while keeping
    core business logic separate from presentation concerns.

Critical Components:
    - Console configuration and setup
    - Panel and table formatting utilities
    - Progress indicators and status displays
    - Error and success message formatting
    - Logging configuration with Rich handlers

Navigation Guide:
    1. Console setup and configuration functions
    2. Display utilities for structured data
    3. Progress and status indication helpers
    4. Error and success message formatting
    5. Logging configuration with Rich integration

Design Decisions:
    - Centralized Rich configuration for consistency
    - Reusable display components for common patterns
    - Separation of presentation from business logic
    - Optional Rich dependency (graceful degradation)
    - Memory-efficient console operations

Dependencies:
    - Used by: All CLI tools requiring Rich formatting
    - Depends on: rich, logging
    - External: None (Rich is optional with fallbacks)
"""

import logging
from typing import Dict, Any, List, Optional, Union
from contextlib import contextmanager

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from rich.logging import RichHandler
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.columns import Columns
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

# Global console instance
_console = None

def get_console() -> 'Console':
    """Get or create the global Rich console instance."""
    global _console
    if _console is None and RICH_AVAILABLE:
        _console = Console(width=None)  # No width limit to prevent truncation
    return _console

def setup_rich_logging(level: int = logging.WARNING) -> None:
    """
    Configure logging with Rich handler if available.
    
    @param level: Logging level (defaults to WARNING for cleaner output)
    @type level: int
    """
    if RICH_AVAILABLE:
        console = get_console()
        logging.basicConfig(
            level=level,
            format="%(message)s",
            datefmt="[%X]",
            handlers=[RichHandler(console=console, rich_tracebacks=True)]
        )
    else:
        logging.basicConfig(
            level=level,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

def print_panel(content: str, title: str = "", style: str = "blue", fit: bool = False) -> None:
    """
    Print content in a Rich panel or fallback to simple print.

    @param content: Content to display
    @param title: Panel title
    @param style: Panel border style
    @param fit: Whether to fit panel to content
    """
    if RICH_AVAILABLE:
        console = get_console()
        if fit:
            console.print(Panel.fit(content, title=title, style=style))
        else:
            console.print(Panel(content, title=title, style=style, width=None))
    else:
        if title:
            print(f"\n=== {title} ===")
        print(content)
        if title:
            print("=" * (len(title) + 8))

def print_table(data: List[Dict[str, Any]], headers: Optional[List[str]] = None, title: str = "") -> None:
    """
    Print data in a Rich table or fallback to simple formatting.
    
    @param data: List of dictionaries to display
    @param headers: Optional headers list
    @param title: Table title
    """
    if not data:
        print("No data to display")
        return
        
    if RICH_AVAILABLE:
        console = get_console()
        table = Table(title=title, show_header=True, header_style="bold magenta")
        
        # Use provided headers or extract from first row
        if headers:
            columns = headers
        else:
            columns = list(data[0].keys()) if data else []
        
        for column in columns:
            table.add_column(column, style="cyan")
        
        for row in data:
            table.add_row(*[str(row.get(col, "")) for col in columns])
        
        console.print(table)
    else:
        if title:
            print(f"\n{title}")
            print("-" * len(title))
        
        if headers:
            columns = headers
        else:
            columns = list(data[0].keys()) if data else []
        
        # Print headers
        print(" | ".join(columns))
        print("-" * (len(" | ".join(columns))))
        
        # Print rows
        for row in data:
            print(" | ".join(str(row.get(col, "")) for col in columns))

def print_success(message: str) -> None:
    """Print success message with appropriate formatting."""
    if RICH_AVAILABLE:
        console = get_console()
        console.print(f"✅ [green]{message}[/green]")
    else:
        print(f"✅ {message}")

def print_error(message: str) -> None:
    """Print error message with appropriate formatting."""
    if RICH_AVAILABLE:
        console = get_console()
        console.print(f"❌ [red]{message}[/red]")
    else:
        print(f"❌ {message}")

def print_warning(message: str) -> None:
    """Print warning message with appropriate formatting."""
    if RICH_AVAILABLE:
        console = get_console()
        console.print(f"⚠️ [yellow]{message}[/yellow]")
    else:
        print(f"⚠️ {message}")

def print_info(message: str) -> None:
    """Print info message with appropriate formatting."""
    if RICH_AVAILABLE:
        console = get_console()
        console.print(f"ℹ️ [blue]{message}[/blue]")
    else:
        print(f"ℹ️ {message}")

@contextmanager
def progress_context(description: str = "Processing..."):
    """
    Context manager for progress indication.
    
    @param description: Progress description
    """
    if RICH_AVAILABLE:
        console = get_console()
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task(description, total=None)
            yield progress, task
    else:
        print(f"{description}")
        yield None, None

def print_key_value_pairs(data: Dict[str, Any], title: str = "") -> None:
    """
    Print key-value pairs in a formatted way.
    
    @param data: Dictionary of key-value pairs
    @param title: Optional title
    """
    if RICH_AVAILABLE:
        console = get_console()
        table = Table(show_header=False, box=box.SIMPLE)
        table.add_column("Key", style="cyan", no_wrap=True)
        table.add_column("Value", style="white")
        
        for key, value in data.items():
            table.add_row(str(key), str(value))
        
        if title:
            console.print(Panel(table, title=title, style="blue"))
        else:
            console.print(table)
    else:
        if title:
            print(f"\n{title}")
            print("-" * len(title))
        
        for key, value in data.items():
            print(f"{key}: {value}")

def print_list_items(items: List[str], title: str = "", numbered: bool = False) -> None:
    """
    Print list items with formatting.
    
    @param items: List of items to display
    @param title: Optional title
    @param numbered: Whether to number the items
    """
    if title:
        print_panel(title, style="blue")
    
    for i, item in enumerate(items, 1):
        if numbered:
            prefix = f"{i}. "
        else:
            prefix = "• "
        
        if RICH_AVAILABLE:
            console = get_console()
            console.print(f"{prefix}{item}")
        else:
            print(f"{prefix}{item}")

def format_file_size(size_bytes: int) -> str:
    """
    Format file size in human-readable format.
    
    @param size_bytes: Size in bytes
    @return: Formatted size string
    """
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.1f} MB"

def print_extraction_summary(text: str, source: str) -> None:
    """
    Print text extraction summary.
    
    @param text: Extracted text
    @param source: Source identifier
    """
    char_count = len(text)
    word_count = len(text.split()) if text.strip() else 0
    line_count = len(text.splitlines()) if text.strip() else 0
    
    summary_data = {
        "Characters": f"{char_count:,}",
        "Words": f"{word_count:,}",
        "Lines": f"{line_count:,}"
    }
    
    print_key_value_pairs(summary_data, "✅ Extraction Complete")
    
    if text.strip():
        print_panel(text, title="📝 Extracted Text", style="white")
    else:
        print_warning("No text was extracted from the source")

def is_rich_available() -> bool:
    """Check if Rich is available for use."""
    return RICH_AVAILABLE
