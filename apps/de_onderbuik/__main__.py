"""
Main entry point for enrichment package CLI.

This allows running the extract workflow directly with:
    python -m apps.enrichment <image_path>

The extract workflow:
    - Detects and extracts text from poster images using vision models
    - Enriches the extracted data with external APIs (Spotify, Google, etc.)
    - Outputs comprehensive event information
"""

import sys

from rich.console import Console
from rich.panel import Panel

console = Console(width=None)  # No width limit to prevent truncation

def main():
    """Main CLI entry point for poster extraction and enrichment."""
    if len(sys.argv) < 2:
        console.print(Panel(
            "[cyan]Usage:[/cyan] python -m apps.enrichment <image_path>\n\n"
            "[yellow]Description:[/yellow]\n"
            "  Extracts text from poster images and enriches with external data\n\n"
            "[yellow]Example:[/yellow]\n"
            "  python -m apps.enrichment images/poster.jpg\n"
            "  python -m apps.enrichment storage/poster_crops/cropped_poster.jpg",
            title="🎨 Poster Extraction & Enrichment",
            style="blue"
        ))
        sys.exit(1)

    # Import and run the combined extraction tool
    from apps.de_onderbuik.scrapers.extract import main as extract_main
    extract_main()

if __name__ == "__main__":
    main()
