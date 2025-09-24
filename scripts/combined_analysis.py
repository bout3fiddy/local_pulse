"""Combined vision + OCR CLI script for poster analysis."""

from __future__ import annotations

import argparse
import json
from typing import Optional

from de_onderbuik.scrapers.extract import run_combined_analysis_cli


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description=(
            "Run the unified vision + OCR poster analysis pipeline and print the structured output."
        )
    )
    parser.add_argument(
        "image_source",
        help="Image URL or file path to analyze",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable Rich progress panels"
    )
    return parser


def run_combined_analysis(argv: Optional[list[str]] = None) -> None:
    """Entry point for running the combined analysis CLI.

    @summary: Parse arguments and invoke the combined vision + OCR analyzer.
    @param argv: Optional argument list for testing; defaults to sys.argv.
    @type argv: Optional[list[str]]
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    run_combined_analysis_cli(
        args.image_source,
        display_progress=not args.no_progress
    )


if __name__ == "__main__":
    run_combined_analysis()
