"""
Test Suite for CopywriterAgent.

Tests the Copywriter Agent (Stage 4 of the enrichment pipeline) that
transforms context documents into structured JSON event copy.

Focus on:
- Compilation happy path and skip logic
- Force recompilation behavior
- Missing context document handling
- Empty LLM response handling
- JSON parse failure handling
- _clean_llm_output code fence removal
- _load_prompt file not found error

Example Usage:
    uv run pytest tests/test_copywriter_agent.py -v
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import (
    CopywriterResult,
    CopywriterAgent,
    _clean_llm_output,
    _load_prompt,
)
from local_pulse.pipeline.enrichment.repositories.copywriter_repository import (
    CopywriterState,
    CopywriterRepository,
)

# --- Fixtures ---


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Mock database connection pool."""
    pool = MagicMock()
    conn = AsyncMock()
    conn.execute = AsyncMock()
    conn.fetchrow = AsyncMock()

    class AcquireContextManager:
        async def __aenter__(self) -> AsyncMock:
            return conn

        async def __aexit__(self, *args: Any) -> None:
            pass

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


@pytest.fixture
def mock_config() -> MagicMock:
    """Mock worker configuration."""
    config = MagicMock()
    config.openrouter_api_key = "test-api-key"
    config.text_model = "test-model"
    config.copywriter_max_tokens = 1234
    return config


@pytest.fixture
def mock_repository() -> MagicMock:
    """Mock copywriter repository with default successful responses."""
    repo = MagicMock(spec=CopywriterRepository)
    repo.get_copywriter_state = AsyncMock(return_value=CopywriterState(None, None, None))
    repo.load_context_document = AsyncMock(
        return_value="# Test Context Document\n\nEvent details here."
    )
    repo.load_poster_region = AsyncMock(return_value=None)
    repo.load_vision_data = AsyncMock(
        return_value=(
            [{"title": "Test Event", "performers": ["Artist 1"]}],
            [{"name": "Artist 1", "entity_type": "musical_performer"}],
            {"event_type": "concert", "genre_hints": ["rock"]},
        )
    )
    repo.load_venue_data = AsyncMock(return_value=None)
    repo.store_structured_output = AsyncMock()
    return repo


VALID_JSON_OUTPUT = json.dumps({
    "event": {
        "title": "Test Event",
        "description": "A test event description.",
        "description_paragraphs": ["Additional details about the event."],
        "genre_tags": ["electronic"],
        "vibe_tags": ["energetic"],
        "type_tags": ["club night"],
        "lineup_text": "Featuring Artist 1.",
        "embed_urls": [],
    },
    "entities": [
        {
            "name": "Artist 1",
            "entity_type": "Artist",
            "description": "A talented performer.",
            "genre_tags": ["electronic"],
            "origin": "Amsterdam, Netherlands",
            "urls": [],
            "embed_urls": [],
        }
    ],
})


@pytest.fixture
def mock_llm_client() -> MagicMock:
    """Mock LLM client that returns valid JSON matching CopywriterOutput."""
    client = MagicMock()
    client.generate_text_async = AsyncMock(side_effect=[VALID_JSON_OUTPUT])
    return client


@pytest.fixture
def prompt_file(tmp_path: Path) -> Path:
    """Create a temporary prompt file."""
    p = tmp_path / "test_prompt.md"
    p.write_text("System prompt for compiler.", encoding="utf-8")
    return p


@pytest.fixture
def copywriter(
    mock_db_pool: MagicMock,
    mock_config: MagicMock,
    mock_repository: MagicMock,
    mock_llm_client: MagicMock,
    prompt_file: Path,
) -> CopywriterAgent:
    """Create CopywriterAgent with all mocked dependencies."""
    return CopywriterAgent(
        db_pool=mock_db_pool,
        config=mock_config,
        repository=mock_repository,
        llm_client=mock_llm_client,
        prompt_path=prompt_file,
    )


# --- Tests for CopywriterResult ---


class TestCopywriterResult:
    """Tests for CopywriterResult dataclass and factory methods."""

    def test_create_success_returns_success_result(self) -> None:
        """create_success should return CopywriterResult with success=True."""
        result = CopywriterResult.create_success(
            poster_id="test-123",
            pulse_script="# Test Script",
            processing_time=2.5,
        )

        assert result.success is True
        assert result.poster_id == "test-123"
        assert result.pulse_script == "# Test Script"
        assert result.processing_time == 2.5
        assert result.error is None

    def test_create_failure_returns_failure_result(self) -> None:
        """create_failure should return CopywriterResult with success=False."""
        result = CopywriterResult.create_failure(
            poster_id="test-456",
            error="Something went wrong",
            processing_time=1.0,
        )

        assert result.success is False
        assert result.poster_id == "test-456"
        assert result.pulse_script is None
        assert result.processing_time == 1.0
        assert result.error == "Something went wrong"


# --- Tests for _clean_llm_output ---


class TestCleanLlmOutput:
    """Tests for _clean_llm_output function."""

    def test_clean_removes_code_fences(self) -> None:
        """Should remove markdown code fences from LLM output."""
        input_text = "```markdown\n# Event Title\n\nContent here.\n```"
        assert _clean_llm_output(input_text) == "# Event Title\n\nContent here."

    def test_clean_handles_only_fences(self) -> None:
        """Should return empty string for only code fences."""
        assert _clean_llm_output("```markdown```") == ""
        assert _clean_llm_output("```") == ""

    def test_clean_preserves_content_without_fences(self) -> None:
        """Should preserve content that doesn't have code fences."""
        input_text = "# Event Title\n\nContent without fences."
        assert _clean_llm_output(input_text) == "# Event Title\n\nContent without fences."

    def test_clean_strips_whitespace(self) -> None:
        """Should strip leading/trailing whitespace."""
        assert _clean_llm_output("   \n# Event Title\n   ") == "# Event Title"

    def test_clean_handles_code_fences_with_newlines(self) -> None:
        """Should handle code fences with proper newlines."""
        assert _clean_llm_output("```\n# Title\n```") == "# Title"

    def test_clean_empty_after_fences(self) -> None:
        """Should return empty string when only code fences with newlines."""
        assert _clean_llm_output("```\n```") == ""
        assert _clean_llm_output("```\n   \n```") == ""
        assert _clean_llm_output("```markdown\n   \n```") == ""

    def test_clean_malformed_fences_missing_closing(self) -> None:
        """Should preserve content when closing fence is missing."""
        input_text = "```markdown\n# Event Title\n\nContent here."
        assert _clean_llm_output(input_text) == "```markdown\n# Event Title\n\nContent here."

    def test_clean_malformed_fences_missing_opening(self) -> None:
        """Should preserve content when opening fence is missing."""
        input_text = "# Event Title\n\nContent here.\n```"
        assert _clean_llm_output(input_text) == "# Event Title\n\nContent here.\n```"

    def test_clean_language_tag_json_stripped(self) -> None:
        """Should strip ```json language tag from fences."""
        input_text = '```json\n{"title": "Event", "venue": "Club"}\n```'
        assert _clean_llm_output(input_text) == '{"title": "Event", "venue": "Club"}'

    def test_clean_language_tag_python_stripped(self) -> None:
        """Should strip ```python language tag from fences."""
        input_text = "```python\nprint('hello')\n```"
        assert _clean_llm_output(input_text) == "print('hello')"

    def test_clean_language_tag_with_extra_spaces(self) -> None:
        """Should handle language tags with various content."""
        input_text = "```md\n# Header\n\nParagraph.\n```"
        assert _clean_llm_output(input_text) == "# Header\n\nParagraph."

    def test_clean_nested_code_fences(self) -> None:
        """Should handle content that contains code fence markers inside."""
        input_text = "```markdown\nHere is code:\n```python\ncode\n```\n```"
        assert _clean_llm_output(input_text) == "Here is code:\n```python\ncode\n```"


# --- Tests for _load_prompt ---


class TestLoadPrompt:
    """Tests for _load_prompt function."""

    def test_load_file_not_found_raises(self, tmp_path: Path) -> None:
        """Should raise FileNotFoundError for missing prompt file."""
        nonexistent_path = tmp_path / "nonexistent_prompt.md"
        with pytest.raises(FileNotFoundError, match="Copywriter prompt not found"):
            _load_prompt(nonexistent_path)

    def test_load_reads_file_content(self, tmp_path: Path) -> None:
        """Should successfully read prompt file content."""
        prompt_file = tmp_path / "test_prompt.md"
        prompt_file.write_text("This is a test prompt.", encoding="utf-8")
        assert _load_prompt(prompt_file) == "This is a test prompt."


# --- Tests for CopywriterAgent.write ---


class TestCopywriterAgentWrite:
    """Tests for CopywriterAgent.write method."""

    @pytest.mark.asyncio
    async def test_write_returns_success_result(
        self,
        copywriter: CopywriterAgent,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should return success result for happy path."""
        result = await copywriter.write("test-poster-123")

        assert result.success is True
        assert result.poster_id == "test-poster-123"
        assert result.pulse_script is not None
        assert result.error is None
        mock_repository.store_structured_output.assert_called_once()

    @pytest.mark.asyncio
    async def test_write_skips_already_compiled(
        self,
        copywriter: CopywriterAgent,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should skip if already compiled and force=False."""
        existing_script = "# Already Compiled Script"
        mock_repository.get_copywriter_state.return_value = CopywriterState(
            compiled_pulse_script=existing_script,
            compiled_at=datetime.now(),
            context_updated_at=datetime.now() - timedelta(minutes=5),
        )

        result = await copywriter.write("test-poster-123", force=False)

        assert result.success is True
        assert result.pulse_script == existing_script
        # LLM should not be called
        mock_llm_client.generate_text_async.assert_not_called()
        # Storage should not be called again
        mock_repository.store_structured_output.assert_not_called()

    @pytest.mark.asyncio
    async def test_write_with_force_recompiles(
        self,
        copywriter: CopywriterAgent,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should recompile when force=True even if already compiled."""
        existing_script = "# Already Compiled Script"
        mock_repository.get_copywriter_state.return_value = CopywriterState(
            compiled_pulse_script=existing_script,
            compiled_at=datetime.now(),
            context_updated_at=datetime.now() - timedelta(minutes=5),
        )
        mock_llm_client.generate_text_async.side_effect = [VALID_JSON_OUTPUT]

        result = await copywriter.write("test-poster-123", force=True)

        assert result.success is True
        # LLM should be called for recompilation
        assert mock_llm_client.generate_text_async.call_count == 1
        # Storage should be called with structured output
        mock_repository.store_structured_output.assert_called_once()

    @pytest.mark.asyncio
    async def test_write_no_context_doc_returns_failure(
        self,
        copywriter: CopywriterAgent,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should return failure if no context document exists."""
        mock_repository.load_context_document.return_value = None

        result = await copywriter.write("test-poster-123")

        assert result.success is False
        assert result.error == "No context document found - run enrichment first"
        mock_llm_client.generate_text_async.assert_not_called()

    @pytest.mark.asyncio
    async def test_write_empty_llm_response_returns_failure(
        self,
        copywriter: CopywriterAgent,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should return failure if LLM returns empty response."""
        mock_llm_client.generate_text_async.side_effect = [""]

        result = await copywriter.write("test-poster-123")

        assert result.success is False
        assert result.error is not None
        assert "empty response" in result.error.lower() or "code fences" in result.error.lower()

    @pytest.mark.asyncio
    async def test_write_handles_llm_exception(
        self,
        copywriter: CopywriterAgent,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should handle and report LLM exceptions."""
        mock_llm_client.generate_text_async.side_effect = RuntimeError("LLM API error")

        result = await copywriter.write("test-poster-123")

        assert result.success is False
        assert "LLM API error" in str(result.error)

    @pytest.mark.asyncio
    async def test_write_stores_structured_output(
        self,
        copywriter: CopywriterAgent,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should store structured output with event_data and entities_data."""
        mock_llm_client.generate_text_async.side_effect = [VALID_JSON_OUTPUT]

        result = await copywriter.write("test-poster-123")

        assert result.success is True
        mock_repository.store_structured_output.assert_called_once()
        call_kwargs = mock_repository.store_structured_output.call_args
        # Verify event_data and entities_data were passed
        assert "event_data" in call_kwargs.kwargs
        assert "entities_data" in call_kwargs.kwargs
        assert call_kwargs.kwargs["event_data"]["title"] == "Test Event"
        assert len(call_kwargs.kwargs["entities_data"]) == 1
        assert call_kwargs.kwargs["entities_data"][0]["name"] == "Artist 1"
        # Verify the search blob was built from upstream vision data
        mock_repository.load_vision_data.assert_called_once_with("test-poster-123")
        mock_repository.load_venue_data.assert_called_once_with("test-poster-123")

    @pytest.mark.asyncio
    async def test_write_passes_tracking_params(
        self,
        copywriter: CopywriterAgent,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should pass tracking parameters to LLM client."""
        await copywriter.write(
            "test-poster-123",
            poster_id_for_tracking="tracking-id",
            run_id="run-456",
        )

        assert mock_llm_client.generate_text_async.call_count == 1
        first_call = mock_llm_client.generate_text_async.call_args_list[0][1]

        assert first_call["poster_id"] == "tracking-id"
        assert first_call["run_id"] == "run-456"
        assert first_call["stage"] == "compile"
        assert first_call["max_tokens"] == copywriter.config.copywriter_max_tokens

    @pytest.mark.asyncio
    async def test_write_cleans_code_fences_from_output(
        self,
        copywriter: CopywriterAgent,
        mock_llm_client: MagicMock,
        mock_repository: MagicMock,
    ) -> None:
        """Write should parse JSON inside code fences successfully."""
        raw_output = f"```json\n{VALID_JSON_OUTPUT}\n```"
        mock_llm_client.generate_text_async.side_effect = [raw_output]

        result = await copywriter.write("test-poster-123")

        assert result.success is True
        assert result.pulse_script is not None
        mock_repository.store_structured_output.assert_called_once()

    @pytest.mark.asyncio
    async def test_write_whitespace_only_returns_failure(
        self,
        copywriter: CopywriterAgent,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should return failure if cleaned output is only whitespace."""
        mock_llm_client.generate_text_async.side_effect = ["   \n\n   "]

        result = await copywriter.write("test-poster-123")

        assert result.success is False

    @pytest.mark.asyncio
    async def test_write_invalid_json_returns_failure(
        self,
        copywriter: CopywriterAgent,
        mock_llm_client: MagicMock,
    ) -> None:
        """Write should return failure when LLM returns non-JSON content."""
        mock_llm_client.generate_text_async.side_effect = ["not json"]

        result = await copywriter.write("test-poster-123")

        assert result.success is False
        assert result.error is not None
        assert "parse" in result.error.lower() or "json" in result.error.lower()
