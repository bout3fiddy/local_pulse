"""
Test Suite for Rich Utilities.

Tests the rich_utils module for console output and formatting functions.

Example Usage:
    uv run pytest tests/test_rich_utils.py -v
"""

import logging
from io import StringIO
from unittest.mock import patch

import pytest
from rich.console import Console
from rich.progress import Progress, TaskID

from local_pulse.shared.cli.rich_utils import (
    format_file_size,
    get_console,
    print_error,
    print_extraction_summary,
    print_key_value_pairs,
    print_panel,
    print_success,
    print_warning,
    progress_context,
    setup_rich_logging,
)


class TestGetConsole:
    """Test get_console function."""

    def test_returns_console_instance(self) -> None:
        """get_console returns a Rich Console instance."""
        console = get_console()
        assert isinstance(console, Console)

    def test_returns_same_instance(self) -> None:
        """get_console returns the same singleton instance."""
        console1 = get_console()
        console2 = get_console()
        assert console1 is console2


class TestFormatFileSize:
    """Test format_file_size function."""

    def test_bytes(self) -> None:
        """Small files display in bytes."""
        assert format_file_size(500) == "500 B"
        assert format_file_size(1) == "1 B"
        assert format_file_size(0) == "0 B"

    def test_kilobytes(self) -> None:
        """Medium files display in KB."""
        assert format_file_size(1024) == "1.0 KB"
        assert format_file_size(2048) == "2.0 KB"
        assert format_file_size(1536) == "1.5 KB"

    def test_megabytes(self) -> None:
        """Large files display in MB."""
        assert format_file_size(1024 * 1024) == "1.0 MB"
        assert format_file_size(5 * 1024 * 1024) == "5.0 MB"
        assert format_file_size(int(1.5 * 1024 * 1024)) == "1.5 MB"


class TestPrintFunctions:
    """Test print_* functions output correctly."""

    def test_print_success_contains_message(self) -> None:
        """print_success outputs the message."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_success("Test success message")
        output_str = output.getvalue()
        assert "Test success message" in output_str

    def test_print_error_contains_message(self) -> None:
        """print_error outputs the message."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_error("Test error message")
        output_str = output.getvalue()
        assert "Test error message" in output_str

    def test_print_warning_contains_message(self) -> None:
        """print_warning outputs the message."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_warning("Test warning message")
        output_str = output.getvalue()
        assert "Test warning message" in output_str


class TestPrintPanel:
    """Test print_panel function."""

    def test_panel_contains_content(self) -> None:
        """print_panel outputs the content."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_panel("Panel content", title="Test Title")
        output_str = output.getvalue()
        assert "Panel content" in output_str

    def test_panel_with_fit_option(self) -> None:
        """print_panel with fit=True outputs content."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_panel("Fit content", title="Fit Title", fit=True)
        output_str = output.getvalue()
        assert "Fit content" in output_str


class TestPrintKeyValuePairs:
    """Test print_key_value_pairs function."""

    def test_displays_key_value_pairs(self) -> None:
        """print_key_value_pairs displays all keys and values."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_key_value_pairs({"Key1": "Value1", "Key2": "Value2"})
        output_str = output.getvalue()
        assert "Key1" in output_str
        assert "Value1" in output_str
        assert "Key2" in output_str
        assert "Value2" in output_str

    def test_displays_with_title(self) -> None:
        """print_key_value_pairs can include a title."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_key_value_pairs({"Key": "Value"}, title="Test Table")
        output_str = output.getvalue()
        assert "Key" in output_str
        assert "Value" in output_str


class TestProgressContext:
    """Test progress_context context manager."""

    def test_yields_progress_and_task(self) -> None:
        """progress_context yields Progress and TaskID (which is int)."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            with progress_context("Testing...") as (progress, task):
                assert isinstance(progress, Progress)
                # TaskID is a NewType of int, so check for int
                assert isinstance(task, int)


class TestPrintExtractionSummary:
    """Test print_extraction_summary function."""

    def test_displays_summary_for_text(self) -> None:
        """print_extraction_summary shows character, word, and line counts."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_extraction_summary("Hello world\nSecond line", "test_source")
        output_str = output.getvalue()
        assert "Characters" in output_str
        assert "Words" in output_str
        assert "Lines" in output_str

    def test_displays_warning_for_empty_text(self) -> None:
        """print_extraction_summary warns when text is empty."""
        output = StringIO()
        console = Console(file=output, force_terminal=True, width=80)
        with patch("local_pulse.shared.cli.rich_utils.get_console", return_value=console):
            print_extraction_summary("", "test_source")
        output_str = output.getvalue()
        assert "No text was extracted" in output_str


class TestSetupRichLogging:
    """Test setup_rich_logging function."""

    def test_configures_logging(self) -> None:
        """setup_rich_logging configures the logging system."""
        # Clear existing handlers
        root_logger = logging.getLogger()
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)

        setup_rich_logging(level=logging.DEBUG)

        # Verify logging is configured
        assert root_logger.level == logging.DEBUG
        assert len(root_logger.handlers) > 0
