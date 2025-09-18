"""
Main entry point for de_onderbuik package CLI tools.

This allows running package modules directly with:
    python -m de_onderbuik <tool> [args...]

Available tools:
    ingest_image - Image OCR and text extraction tool
"""

import sys
from rich.console import Console
from rich.panel import Panel

console = Console()

def main():
    """Main CLI dispatcher for de_onderbuik tools."""
    if len(sys.argv) < 2:
        console.print(Panel(
            "[cyan]Usage:[/cyan] python -m de_onderbuik <tool> [args...]\n\n"
            "[yellow]Available tools:[/yellow]\n"
            "  [green]ingest_image[/green] - Extract text from images using OCR\n\n"
            "[yellow]Examples:[/yellow]\n"
            "  python -m de_onderbuik ingest_image poster.jpg\n"
            "  python -m de_onderbuik ingest_image https://example.com/image.png",
            title="🛠️ de_onderbuik CLI Tools",
            style="blue"
        ))
        sys.exit(1)
    
    tool = sys.argv[1]
    
    if tool == "ingest_image":
        # Import and run the image ingestion tool
        from de_onderbuik.ingest_image import main as ingest_main
        # Remove the tool name from argv so ingest_image sees the right args
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        ingest_main()
    else:
        console.print(Panel(
            f"❌ [red]Unknown tool:[/red] {tool}\n\n"
            "[yellow]Available tools:[/yellow]\n"
            "  [green]ingest_image[/green] - Extract text from images using OCR",
            title="Error",
            style="red"
        ))
        sys.exit(1)

if __name__ == "__main__":
    main()
