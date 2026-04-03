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
    - Memory-efficient console operations

Dependencies:
    - Used by: All CLI tools requiring Rich formatting
    - Depends on: rich, logging
"""

import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from rich import box
from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TaskID, TextColumn
from rich.table import Table

from local_pulse.shared.enrichment_constants import BYTES_IN_KB

# Global console instance
_console: Console | None = None


def get_console() -> Console:
    """Get or create the global Rich console instance."""
    global _console
    if _console is None:
        _console = Console(width=None)  # No width limit to prevent truncation
    return _console


def setup_rich_logging(level: int = logging.WARNING) -> None:
    """
    Configure logging with Rich handler.

    @param level: Logging level (defaults to WARNING for cleaner output)
    @type level: int
    """
    console = get_console()
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


def print_panel(content: str, title: str = "", style: str = "blue", *, fit: bool = False) -> None:
    """
    Print content in a Rich panel.

    @param content: Content to display
    @param title: Panel title
    @param style: Panel border style
    @param fit: Whether to fit panel to content
    """
    console = get_console()
    if fit:
        console.print(Panel.fit(content, title=title, style=style))
    else:
        console.print(Panel(content, title=title, style=style, width=None))


def print_success(message: str) -> None:
    """Print success message with Rich formatting."""
    console = get_console()
    console.print(f"✅ [green]{message}[/green]")


def print_error(message: str) -> None:
    """Print error message with Rich formatting."""
    console = get_console()
    console.print(f"❌ [red]{message}[/red]")


def print_warning(message: str) -> None:
    """Print warning message with Rich formatting."""
    console = get_console()
    console.print(f"⚠️ [yellow]{message}[/yellow]")


@contextmanager
def progress_context(
    description: str = "Processing...",
) -> Generator[tuple[Progress, TaskID], None, None]:
    """
    Context manager for progress indication.

    @param description: Progress description
    """
    console = get_console()
    with Progress(
        SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console
    ) as progress:
        task = progress.add_task(description, total=None)
        yield progress, task


def print_key_value_pairs(data: dict[str, Any], title: str = "") -> None:
    """
    Print key-value pairs in a formatted way using Rich table.

    @param data: Dictionary of key-value pairs
    @param title: Optional title
    """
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


def format_file_size(size_bytes: int) -> str:
    """
    Format file size in human-readable format.

    @param size_bytes: Size in bytes
    @return: Formatted size string
    """
    if size_bytes < BYTES_IN_KB:
        return f"{size_bytes} B"
    elif size_bytes < BYTES_IN_KB * BYTES_IN_KB:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (BYTES_IN_KB * BYTES_IN_KB):.1f} MB"


def print_extraction_summary(text: str, _source: str) -> None:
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
        "Lines": f"{line_count:,}",
    }

    print_key_value_pairs(summary_data, "✅ Extraction Complete")

    if text.strip():
        print_panel(text, title="📝 Extracted Text", style="white")
    else:
        print_warning("No text was extracted from the source")
