#!/usr/bin/env python3
"""
CPU OCR CLI - Simple command-line interface for CPU-based OCR extraction.

Usage: python cpu_ocr_cli.py <image_path>

This CLI provides a simple interface to extract text from poster images using CPU-based OCR.
It outputs the extracted text, confidence score, and processing time in a clean format.

Critical Components:
- Single argument interface (image path)
- Fast OCR strategy for quick results
- Clean, readable output format
- Error handling for invalid images
- Rich formatting for better UX

Navigation:
- main(): CLI entry point and argument parsing
- extract_and_display(): Core extraction and display logic
- format_output(): Clean output formatting

Design Choices:
- Uses FAST strategy by default for speed
- Minimal dependencies and setup
- Clean output without verbose logging
- Error messages to stderr, results to stdout
- Exit codes for programmatic usage
"""

import sys
import argparse
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

# Add the project root to Python path
sys.path.append(str(Path(__file__).parent.parent))

from de_onderbuik.extractors.cpu_ocr_extractor import CPUOCRExtractor, OCRStrategy

console = Console()


def extract_and_display(image_path: str) -> int:
    """
    Extract text from image and display results.
    
    Args:
        image_path: Path to the image file
        
    Returns:
        Exit code (0 for success, 1 for error)
    """
    # Validate image path
    if not Path(image_path).exists():
        console.print(f"❌ [red]Error: Image not found: {image_path}[/red]", file=sys.stderr)
        return 1
    
    try:
        # Initialize extractor with fast strategy for CLI usage
        extractor = CPUOCRExtractor(default_strategy=OCRStrategy.FAST)
        
        # Extract text
        console.print(f"🔍 [cyan]Processing: {Path(image_path).name}[/cyan]")
        result = extractor.extract_text(image_path, apply_preprocessing=True)
        
        # Display results
        format_output(result, image_path)
        
        return 0
        
    except Exception as e:
        console.print(f"❌ [red]Error processing image: {str(e)}[/red]", file=sys.stderr)
        return 1


def format_output(result, image_path: str) -> None:
    """
    Format and display OCR results in a clean format.
    
    Args:
        result: OCRResult object
        image_path: Path to the processed image
    """
    # Header
    console.print(f"\n📸 [bold cyan]OCR Results for {Path(image_path).name}[/bold cyan]")
    console.print("─" * 60)
    
    # Metrics
    console.print(f"⏱️  Processing time: [green]{result.processing_time:.2f}s[/green]")
    console.print(f"📊 Confidence: [yellow]{result.confidence:.1f}%[/yellow]")
    console.print(f"📝 Words extracted: [blue]{result.word_count}[/blue]")
    console.print(f"🔤 Characters: [blue]{result.char_count}[/blue]")
    console.print(f"🔍 Strategy: [magenta]{result.strategy.value}[/magenta]")
    
    if result.preprocessing_applied:
        console.print(f"🔧 Preprocessing: [dim]{', '.join(result.preprocessing_applied)}[/dim]")
    
    console.print()
    
    # Extracted text
    if result.text.strip():
        # Truncate very long text for CLI display
        display_text = result.text.strip()
        if len(display_text) > 1000:
            display_text = display_text[:1000] + "\n... (truncated)"
        
        console.print(Panel(
            display_text,
            title="[bold green]Extracted Text[/bold green]",
            style="green",
            expand=False
        ))
    else:
        console.print("[yellow]⚠️  No text extracted from image[/yellow]")
    
    # Hash for deduplication
    if result.text_hash:
        console.print(f"\n🏷️  Text hash: [dim]{result.text_hash}[/dim]")


def main() -> int:
    """
    Main CLI entry point.
    
    Returns:
        Exit code
    """
    parser = argparse.ArgumentParser(
        description="Extract text from poster images using CPU-based OCR",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cpu_ocr_cli.py poster.jpg
  python cpu_ocr_cli.py /path/to/event_poster.png
        """
    )
    
    parser.add_argument(
        "image_path",
        help="Path to the image file to process"
    )
    
    parser.add_argument(
        "--strategy",
        choices=["fast", "balanced", "thorough"],
        default="fast",
        help="OCR strategy to use (default: fast)"
    )
    
    parser.add_argument(
        "--no-preprocessing",
        action="store_true",
        help="Skip image preprocessing"
    )
    
    # Parse arguments
    if len(sys.argv) == 1:
        parser.print_help()
        return 1
    
    args = parser.parse_args()
    
    # Override strategy if specified
    if args.strategy != "fast":
        strategy_map = {
            "fast": OCRStrategy.FAST,
            "balanced": OCRStrategy.BALANCED,
            "thorough": OCRStrategy.THOROUGH
        }
        
        try:
            extractor = CPUOCRExtractor(default_strategy=strategy_map[args.strategy])
            result = extractor.extract_text(
                args.image_path, 
                apply_preprocessing=not args.no_preprocessing
            )
            format_output(result, args.image_path)
            return 0
        except Exception as e:
            console.print(f"❌ [red]Error: {str(e)}[/red]", file=sys.stderr)
            return 1
    else:
        # Use the simple extract_and_display for default fast strategy
        return extract_and_display(args.image_path)


if __name__ == "__main__":
    sys.exit(main())
