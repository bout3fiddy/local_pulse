"""
Test Suite for PulseScriptCompiler.

Tests the Pulse Script compiler (Stage 3 of the enrichment pipeline) that
transforms context documents into structured Pulse Script markdown.

Focus on:
- Compilation happy path and skip logic
- Force recompilation behavior
- Missing context document handling
- Empty LLM response handling
- _clean_llm_output code fence removal
- _load_prompt file not found error

Example Usage:
    uv run pytest tests/test_pulse_compiler.py -v
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.compiler.pulse_compiler import (
    CompilationResult,
    PulseScriptCompiler,
    _clean_llm_output,
    _load_prompt,
)
from local_pulse.pipeline.enrichment.repositories.compiler_repository import (
    CompilationState,
    CompilerRepository,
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
    config.compiler_max_tokens = 1234
    return config


@pytest.fixture
def mock_repository() -> MagicMock:
    """Mock compiler repository with default successful responses."""
    repo = MagicMock(spec=CompilerRepository)
    repo.get_existing_pulse_script = AsyncMock(return_value=None)
    repo.get_compilation_state = AsyncMock(return_value=CompilationState(None, None, None))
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
    repo.store_compilation_result = AsyncMock()
    return repo


@pytest.fixture
def mock_llm_client() -> MagicMock:
    """Mock LLM client that returns valid Pulse Script."""
    client = MagicMock()
    client.generate_text_async = AsyncMock(side_effect=["# Event Title\n\nCompiled event content."])
    return client


@pytest.fixture
def prompt_file(tmp_path: Path) -> Path:
    """Create a temporary prompt file."""
    p = tmp_path / "test_prompt.md"
    p.write_text("System prompt for compiler.", encoding="utf-8")
    return p


@pytest.fixture
def compiler(
    mock_db_pool: MagicMock,
    mock_config: MagicMock,
    mock_repository: MagicMock,
    mock_llm_client: MagicMock,
    prompt_file: Path,
) -> PulseScriptCompiler:
    """Create PulseScriptCompiler with all mocked dependencies."""
    return PulseScriptCompiler(
        db_pool=mock_db_pool,
        config=mock_config,
        repository=mock_repository,
        llm_client=mock_llm_client,
        prompt_path=prompt_file,
    )


# --- Tests for CompilationResult ---


class TestCompilationResult:
    """Tests for CompilationResult dataclass and factory methods."""

    def test_create_success_returns_success_result(self) -> None:
        """create_success should return CompilationResult with success=True."""
        result = CompilationResult.create_success(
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
        """create_failure should return CompilationResult with success=False."""
        result = CompilationResult.create_failure(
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
        with pytest.raises(FileNotFoundError, match="Compiler prompt not found"):
            _load_prompt(nonexistent_path)

    def test_load_reads_file_content(self, tmp_path: Path) -> None:
        """Should successfully read prompt file content."""
        prompt_file = tmp_path / "test_prompt.md"
        prompt_file.write_text("This is a test prompt.", encoding="utf-8")
        assert _load_prompt(prompt_file) == "This is a test prompt."


# --- Tests for PulseScriptCompiler.compile ---


class TestPulseScriptCompilerCompile:
    """Tests for PulseScriptCompiler.compile method."""

    @pytest.mark.asyncio
    async def test_compile_returns_success_result(
        self,
        compiler: PulseScriptCompiler,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should return success result for happy path."""
        result = await compiler.compile("test-poster-123")

        assert result.success is True
        assert result.poster_id == "test-poster-123"
        assert result.pulse_script is not None
        assert result.error is None
        mock_repository.store_compilation_result.assert_called_once()

    @pytest.mark.asyncio
    async def test_compile_skips_already_compiled(
        self,
        compiler: PulseScriptCompiler,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should skip if already compiled and force=False."""
        existing_script = "# Already Compiled Script"
        mock_repository.get_compilation_state.return_value = CompilationState(
            compiled_pulse_script=existing_script,
            compiled_at=datetime.now(),
            context_updated_at=datetime.now() - timedelta(minutes=5),
        )

        result = await compiler.compile("test-poster-123", force=False)

        assert result.success is True
        assert result.pulse_script == existing_script
        # LLM should not be called
        mock_llm_client.generate_text_async.assert_not_called()
        # Storage should not be called again
        mock_repository.store_compilation_result.assert_not_called()

    @pytest.mark.asyncio
    async def test_compile_with_force_recompiles(
        self,
        compiler: PulseScriptCompiler,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should recompile when force=True even if already compiled."""
        existing_script = "# Already Compiled Script"
        mock_repository.get_compilation_state.return_value = CompilationState(
            compiled_pulse_script=existing_script,
            compiled_at=datetime.now(),
            context_updated_at=datetime.now() - timedelta(minutes=5),
        )
        mock_llm_client.generate_text_async.side_effect = ["# Newly Compiled Script"]

        result = await compiler.compile("test-poster-123", force=True)

        assert result.success is True
        # LLM should be called for recompilation
        assert mock_llm_client.generate_text_async.call_count == 1
        # Storage should be called with new script
        mock_repository.store_compilation_result.assert_called_once()

    @pytest.mark.asyncio
    async def test_compile_no_context_doc_returns_failure(
        self,
        compiler: PulseScriptCompiler,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should return failure if no context document exists."""
        mock_repository.load_context_document.return_value = None

        result = await compiler.compile("test-poster-123")

        assert result.success is False
        assert result.error == "No context document found - run enrichment first"
        mock_llm_client.generate_text_async.assert_not_called()

    @pytest.mark.asyncio
    async def test_compile_empty_llm_response_returns_failure(
        self,
        compiler: PulseScriptCompiler,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should return failure if LLM returns empty response."""
        mock_llm_client.generate_text_async.side_effect = [""]

        result = await compiler.compile("test-poster-123")

        assert result.success is False
        assert result.error is not None
        assert "empty response" in result.error.lower() or "code fences" in result.error.lower()

    @pytest.mark.asyncio
    async def test_compile_handles_llm_exception(
        self,
        compiler: PulseScriptCompiler,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should handle and report LLM exceptions."""
        mock_llm_client.generate_text_async.side_effect = RuntimeError("LLM API error")

        result = await compiler.compile("test-poster-123")

        assert result.success is False
        assert "LLM API error" in str(result.error)

    @pytest.mark.asyncio
    async def test_compile_stores_search_blob(
        self,
        compiler: PulseScriptCompiler,
        mock_repository: MagicMock,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should store compilation output after successful compilation."""
        mock_llm_client.generate_text_async.side_effect = [
            "# Test Event\n\nEvent content.",
            '{"credits": []}',
        ]

        result = await compiler.compile("test-poster-123")

        assert result.success is True
        mock_repository.store_compilation_result.assert_called_once()
        # Verify the search blob was built from structured data (not markdown reparse)
        mock_repository.load_vision_data.assert_called_once_with("test-poster-123")
        mock_repository.load_venue_data.assert_called_once_with("test-poster-123")

    @pytest.mark.asyncio
    async def test_compile_passes_tracking_params(
        self,
        compiler: PulseScriptCompiler,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should pass tracking parameters to LLM client."""
        await compiler.compile(
            "test-poster-123",
            poster_id_for_tracking="tracking-id",
            run_id="run-456",
        )

        assert mock_llm_client.generate_text_async.call_count == 1
        first_call = mock_llm_client.generate_text_async.call_args_list[0][1]

        assert first_call["poster_id"] == "tracking-id"
        assert first_call["run_id"] == "run-456"
        assert first_call["stage"] == "compile"
        assert first_call["max_tokens"] == compiler.config.compiler_max_tokens

    @pytest.mark.asyncio
    async def test_compile_cleans_code_fences_from_output(
        self,
        compiler: PulseScriptCompiler,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should clean code fences from LLM response."""
        raw_output = "```markdown\n# Clean Me\n```"
        mock_llm_client.generate_text_async.side_effect = [raw_output]

        result = await compiler.compile("test-poster-123")

        assert result.success is True
        assert result.pulse_script is not None
        assert "```" not in result.pulse_script

    @pytest.mark.asyncio
    async def test_compile_normalizes_html_entities_before_store(
        self,
        compiler: PulseScriptCompiler,
        mock_llm_client: MagicMock,
        mock_repository: MagicMock,
    ) -> None:
        """Compile should decode HTML entities before persistence."""
        encoded_output = "# M&gt;O&gt;S\n\nAT&amp;T &#39;Live&#39; &quot;Tonight&quot;"
        mock_llm_client.generate_text_async.side_effect = [encoded_output]

        result = await compiler.compile("test-poster-123")

        assert result.success is True
        assert result.pulse_script == "# M>O>S\n\nAT&T 'Live' \"Tonight\""
        store_call = mock_repository.store_compilation_result.call_args
        assert store_call is not None
        assert store_call.args[1] == "# M>O>S\n\nAT&T 'Live' \"Tonight\""

    @pytest.mark.asyncio
    async def test_compile_whitespace_only_returns_failure(
        self,
        compiler: PulseScriptCompiler,
        mock_llm_client: MagicMock,
    ) -> None:
        """Compile should return failure if cleaned output is only whitespace."""
        mock_llm_client.generate_text_async.side_effect = ["   \n\n   "]

        result = await compiler.compile("test-poster-123")

        assert result.success is False


class TestPulseScriptCompilerHeadlinerDedupe:
    """Tests for headliner Spotify deduplication helpers."""

    def test_extract_headliner_spotify_url(self, compiler: PulseScriptCompiler) -> None:
        context_doc = """
        ## ENTITIES
        - Artist (musical_performer)

        === HEADLINER ===
        Name: Artist
        Spotify URL: https://open.spotify.com/artist/abc123
        """

        result = compiler._extract_headliner_spotify_url(context_doc)

        assert result == "https://open.spotify.com/artist/abc123"

    def test_dedupe_removes_headliner_url_from_entities(
        self, compiler: PulseScriptCompiler
    ) -> None:
        url = "https://open.spotify.com/artist/abc123"
        pulse_script = f"# Event Title\n\n{url}\n\n## Entity: Artist\n\n{url}\n"

        result = compiler._dedupe_headliner_spotify(pulse_script, url)

        assert result.count(url) == 1

    def test_dedupe_keeps_first_when_only_in_entities(self, compiler: PulseScriptCompiler) -> None:
        url = "https://open.spotify.com/artist/abc123"
        pulse_script = f"# Event Title\n\n## Entity: Artist\n\n{url}\n{url}\n"

        result = compiler._dedupe_headliner_spotify(pulse_script, url)

        assert result.count(url) == 1
        assert result.split("## Entity:")[0].count(url) == 1
        assert "## Entity:" in result

    def test_dedupe_removes_embed_variant_from_entities(
        self, compiler: PulseScriptCompiler
    ) -> None:
        url = "https://open.spotify.com/artist/abc123"
        embed_url = "https://open.spotify.com/embed/artist/abc123?utm_source=generator"
        pulse_script = f"# Event Title\n\n{url}\n\n## Entity: Artist\n\n{embed_url}\n"

        result = compiler._dedupe_headliner_spotify(pulse_script, url)

        assert url in result
        assert embed_url not in result

    def test_dedupe_tracks_duplicate_spotify_embeds(
        self,
        compiler: PulseScriptCompiler,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        url = "https://open.spotify.com/artist/abc123"
        pulse_script = f"# Event Title\n\n{url}\n{url}\n"

        calls: list[tuple[str, int]] = []

        def _fake_increment(name: str, value: int = 1) -> None:
            calls.append((name, value))

        monkeypatch.setattr(
            "local_pulse.pipeline.enrichment.compiler.pulse_compiler.increment_metric",
            _fake_increment,
        )

        compiler._dedupe_headliner_spotify(pulse_script, url)

        assert ("duplicate_spotify_embed", 1) in calls

    def test_dedupe_strips_non_headliner_spotify_in_main(
        self, compiler: PulseScriptCompiler
    ) -> None:
        headliner_url = "https://open.spotify.com/artist/abc123"
        other_url = "https://open.spotify.com/artist/xyz999"
        pulse_script = f"# Event Title\n\n{other_url}\n\n## Entity: Artist\n\n{headliner_url}\n"

        result = compiler._dedupe_headliner_spotify(pulse_script, headliner_url)

        main_content = result.split("## Entity:")[0]
        assert other_url not in main_content
        assert headliner_url in result


class TestPulseScriptCompilerEntityNormalization:
    """Tests for compiler-level HTML entity normalization."""

    def test_finalize_normalizes_html_entities(self, compiler: PulseScriptCompiler) -> None:
        pulse_script = "M&gt;O&gt;S &amp; Friends &#39;Night&#39; &quot;Live&quot;"

        result = compiler._finalize_pulse_script(pulse_script, None)

        assert result == "M>O>S & Friends 'Night' \"Live\""

    def test_finalize_preserves_cleaned_output_when_unescape_fails(
        self,
        compiler: PulseScriptCompiler,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def _raise_unescape_failure(_: str) -> str:
            raise ValueError("boom")

        monkeypatch.setattr(
            "local_pulse.pipeline.enrichment.compiler.pulse_compiler.unescape",
            _raise_unescape_failure,
        )

        result = compiler._finalize_pulse_script("M&gt;O&gt;S", None)

        assert result == "M&gt;O&gt;S"
