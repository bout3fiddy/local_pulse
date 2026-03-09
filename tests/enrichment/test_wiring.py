"""
Tests for composition-root wiring modules and CompilerStageAdapter.

Covers:
    - ``build_pre_enrichment_processor`` factory assembles all collaborators
    - ``build_deep_enrichment_processor`` factory assembles all collaborators
    - ``CompilerStageAdapter`` wraps PulseScriptCompiler in the base lifecycle
    - ``build_compiler_stage_adapter`` factory wires the adapter
    - Processor constructors accept injected repos (DIP)

Usage:
    uv run pytest tests/enrichment/test_wiring.py -v
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.compiler.compiler_stage_adapter import (
    CompilerStageAdapter,
    CompilerStageResult,
    build_compiler_stage_adapter,
)
from local_pulse.pipeline.enrichment.compiler.pulse_compiler import CompilationResult
from local_pulse.pipeline.enrichment.config import WorkerConfig
from local_pulse.pipeline.enrichment.core.base_processor import BaseEnrichmentProcessor
from local_pulse.pipeline.enrichment.deep_enrichment import DeepEnrichmentProcessor
from local_pulse.pipeline.enrichment.pre_enrichment import PreEnrichmentProcessor

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Mock database connection pool with async context managers."""
    pool = MagicMock()

    class TransactionContextManager:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *args):
            return None

    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.fetch = AsyncMock()
    conn.fetchval = AsyncMock()
    conn.execute = AsyncMock()
    conn.executemany = AsyncMock()
    conn.transaction.return_value = TransactionContextManager()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *args):
            return None

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


@pytest.fixture
def mock_config() -> MagicMock:
    """Mock worker configuration."""
    config = MagicMock(spec=WorkerConfig)
    config.openrouter_api_key = "test_api_key"
    config.multimodal_model = "google/gemini-2.0-flash-lite"
    config.text_model = "google/gemini-2.0-flash-lite"
    config.scraper_model = None
    config.matcher_model = None
    config.spotify_client_id = None
    config.spotify_client_secret = None
    config.soundcloud_client_id = None
    config.soundcloud_client_secret = None
    config.google_places_api_key = None
    config.entity_cache_ttl_days = 30
    config.batch_size = 10
    config.vision_max_tokens = 4096
    config.scraper_max_tokens = 4096
    config.compiler_max_tokens = 4096
    config.soundcloud_timeout_seconds = 15
    return config


# ---------------------------------------------------------------------------
# Wiring: PreEnrichmentProcessor
# ---------------------------------------------------------------------------


class TestPreEnrichmentWiring:
    """Tests for build_pre_enrichment_processor factory."""

    def test_factory_returns_pre_enrichment_processor(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should return a fully-wired PreEnrichmentProcessor."""
        from local_pulse.pipeline.enrichment.wiring import build_pre_enrichment_processor

        processor = build_pre_enrichment_processor(mock_db_pool, mock_config)

        assert isinstance(processor, PreEnrichmentProcessor)
        assert isinstance(processor, BaseEnrichmentProcessor)

    def test_factory_injects_repositories(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should inject poster_repo and event_repo."""
        from local_pulse.pipeline.enrichment.wiring import build_pre_enrichment_processor

        processor = build_pre_enrichment_processor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None
        assert processor.poster_repo.db_pool is mock_db_pool
        assert processor.event_repo.db_pool is mock_db_pool

    def test_factory_injects_services(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should inject all service collaborators."""
        from local_pulse.pipeline.enrichment.wiring import build_pre_enrichment_processor

        processor = build_pre_enrichment_processor(mock_db_pool, mock_config)

        assert processor.vision_processor is not None
        assert processor.content_moderator is not None
        assert processor.venue_resolver is not None
        assert processor.vision_storage is not None


class TestPreEnrichmentProcessorDIP:
    """Tests that PreEnrichmentProcessor accepts injected repos."""

    def test_accepts_injected_poster_repo(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Constructor should use injected poster_repo instead of creating one."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()

        processor = PreEnrichmentProcessor(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
        )

        assert processor.poster_repo is mock_poster_repo
        assert processor.event_repo is mock_event_repo

    def test_creates_default_repos_when_not_injected(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Constructor should create default repos when not injected."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None


# ---------------------------------------------------------------------------
# Wiring: DeepEnrichmentProcessor
# ---------------------------------------------------------------------------


class TestDeepEnrichmentWiring:
    """Tests for build_deep_enrichment_processor factory."""

    def test_factory_returns_deep_enrichment_processor(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should return a fully-wired DeepEnrichmentProcessor."""
        from local_pulse.pipeline.enrichment.wiring import build_deep_enrichment_processor

        processor = build_deep_enrichment_processor(mock_db_pool, mock_config)

        assert isinstance(processor, DeepEnrichmentProcessor)
        assert isinstance(processor, BaseEnrichmentProcessor)

    def test_factory_injects_repositories(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should inject poster_repo and event_repo."""
        from local_pulse.pipeline.enrichment.wiring import build_deep_enrichment_processor

        processor = build_deep_enrichment_processor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None
        assert processor.poster_repo.db_pool is mock_db_pool
        assert processor.event_repo.db_pool is mock_db_pool

    def test_factory_injects_services(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should inject all service collaborators."""
        from local_pulse.pipeline.enrichment.wiring import build_deep_enrichment_processor

        processor = build_deep_enrichment_processor(mock_db_pool, mock_config)

        assert processor.entity_cache is not None
        assert processor.entity_validator is not None
        assert processor._entity_ranker is not None
        assert processor._provider_registry is not None
        assert processor._enrichment_runner is not None
        assert processor._entity_store is not None
        assert processor._context_updater is not None


class TestDeepEnrichmentProcessorDIP:
    """Tests that DeepEnrichmentProcessor accepts injected repos."""

    def test_accepts_injected_poster_repo(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Constructor should use injected poster_repo instead of creating one."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()

        processor = DeepEnrichmentProcessor(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
        )

        assert processor.poster_repo is mock_poster_repo
        assert processor.event_repo is mock_event_repo

    def test_creates_default_repos_when_not_injected(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Constructor should create default repos when not injected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)

        assert processor.poster_repo is not None
        assert processor.event_repo is not None


# ---------------------------------------------------------------------------
# CompilerStageAdapter
# ---------------------------------------------------------------------------


class TestCompilerStageAdapter:
    """Tests for CompilerStageAdapter lifecycle contract."""

    def test_extends_base_processor(self, mock_db_pool: MagicMock, mock_config: MagicMock) -> None:
        """CompilerStageAdapter should extend BaseEnrichmentProcessor."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()
        mock_compiler = MagicMock()

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        assert isinstance(adapter, BaseEnrichmentProcessor)

    def test_stage_name(self, mock_db_pool: MagicMock, mock_config: MagicMock) -> None:
        """stage_name should return 'compile'."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()
        mock_compiler = MagicMock()

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        assert adapter.stage_name == "compile"

    def test_final_status(self, mock_db_pool: MagicMock, mock_config: MagicMock) -> None:
        """_get_final_status should return 'compiled'."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()
        mock_compiler = MagicMock()

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        assert adapter._get_final_status() == "compiled"

    def test_create_error_result(self, mock_db_pool: MagicMock, mock_config: MagicMock) -> None:
        """_create_error_result should produce a CompilerStageResult."""
        mock_poster_repo = MagicMock()
        mock_event_repo = MagicMock()
        mock_compiler = MagicMock()

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        result = adapter._create_error_result("poster-1", "boom", 1.5)

        assert isinstance(result, CompilerStageResult)
        assert result.success is False
        assert result.poster_id == "poster-1"
        assert result.error == "boom"
        assert result.processing_time == 1.5

    @pytest.mark.asyncio
    async def test_process_delegates_to_compiler(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """process() should delegate to the underlying PulseScriptCompiler.compile()."""
        mock_poster_repo = MagicMock()
        mock_poster_repo.flush_cost_metrics = AsyncMock()
        mock_poster_repo.update_status = AsyncMock()
        mock_event_repo = MagicMock()

        mock_compiler = MagicMock()
        compile_result = CompilationResult(
            success=True,
            poster_id="poster-1",
            pulse_script="# Hello",
            processing_time=0.5,
        )
        mock_compiler.compile = AsyncMock(return_value=compile_result)

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        result = await adapter.process("poster-1")

        assert result.success is True
        assert result.poster_id == "poster-1"
        assert result.pulse_script == "# Hello"
        # The base class should have called flush_cost_metrics on success
        mock_poster_repo.flush_cost_metrics.assert_called_once()
        # The base class should have called update_status on success
        mock_poster_repo.update_status.assert_called_once_with("poster-1", "compiled")

    @pytest.mark.asyncio
    async def test_process_handles_compile_failure(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """process() should handle compile failure gracefully."""
        mock_poster_repo = MagicMock()
        mock_poster_repo.flush_cost_metrics = AsyncMock()
        mock_poster_repo.update_status = AsyncMock()
        mock_event_repo = MagicMock()

        mock_compiler = MagicMock()
        compile_result = CompilationResult(
            success=False,
            poster_id="poster-1",
            error="No context document found",
            processing_time=0.1,
        )
        mock_compiler.compile = AsyncMock(return_value=compile_result)

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        result = await adapter.process("poster-1")

        assert result.success is False
        assert "No context document found" in (result.error or "")
        # Should NOT flush cost metrics on failure
        mock_poster_repo.flush_cost_metrics.assert_not_called()

    @pytest.mark.asyncio
    async def test_process_handles_exception(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """process() should catch and wrap exceptions from the compiler."""
        mock_poster_repo = MagicMock()
        mock_poster_repo.flush_cost_metrics = AsyncMock()
        mock_event_repo = MagicMock()

        mock_compiler = MagicMock()
        mock_compiler.compile = AsyncMock(side_effect=RuntimeError("LLM timeout"))

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        result = await adapter.process("poster-1")

        assert result.success is False
        assert "LLM timeout" in (result.error or "")
        assert result.processing_time > 0

    @pytest.mark.asyncio
    async def test_run_id_forwarded_to_compiler(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """The run_id from process lifecycle should be forwarded to compile()."""
        mock_poster_repo = MagicMock()
        mock_poster_repo.flush_cost_metrics = AsyncMock()
        mock_poster_repo.update_status = AsyncMock()
        mock_event_repo = MagicMock()

        mock_compiler = MagicMock()
        compile_result = CompilationResult(
            success=True,
            poster_id="poster-1",
            pulse_script="# test",
            processing_time=0.3,
        )
        mock_compiler.compile = AsyncMock(return_value=compile_result)

        adapter = CompilerStageAdapter(
            mock_db_pool,
            mock_config,
            poster_repo=mock_poster_repo,
            event_repo=mock_event_repo,
            compiler=mock_compiler,
        )

        await adapter.process("poster-1")

        # Verify compile was called with a run_id (UUID string)
        call_kwargs = mock_compiler.compile.call_args
        run_id = call_kwargs.kwargs.get("run_id") or call_kwargs[1].get("run_id")
        assert run_id is not None
        assert isinstance(run_id, str)
        assert len(run_id) == 36  # UUID format


class TestBuildCompilerStageAdapter:
    """Tests for build_compiler_stage_adapter factory."""

    def test_factory_returns_adapter(self, mock_db_pool: MagicMock, mock_config: MagicMock) -> None:
        """Factory should return a CompilerStageAdapter instance."""
        adapter = build_compiler_stage_adapter(mock_db_pool, mock_config)

        assert isinstance(adapter, CompilerStageAdapter)
        assert isinstance(adapter, BaseEnrichmentProcessor)

    def test_factory_injects_repositories(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """Factory should inject poster_repo and event_repo."""
        adapter = build_compiler_stage_adapter(mock_db_pool, mock_config)

        assert adapter.poster_repo is not None
        assert adapter.event_repo is not None
        assert adapter.poster_repo.db_pool is mock_db_pool
        assert adapter.event_repo.db_pool is mock_db_pool


# ---------------------------------------------------------------------------
# Uniform lifecycle contract verification
# ---------------------------------------------------------------------------


class TestUniformLifecycleContract:
    """Verify that all three stage types follow the same lifecycle."""

    def test_all_stages_extend_base_processor(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """All three stage types should extend BaseEnrichmentProcessor."""
        from local_pulse.pipeline.enrichment.wiring import (
            build_deep_enrichment_processor,
            build_pre_enrichment_processor,
        )

        pre = build_pre_enrichment_processor(mock_db_pool, mock_config)
        deep = build_deep_enrichment_processor(mock_db_pool, mock_config)
        compiler = build_compiler_stage_adapter(mock_db_pool, mock_config)

        assert isinstance(pre, BaseEnrichmentProcessor)
        assert isinstance(deep, BaseEnrichmentProcessor)
        assert isinstance(compiler, BaseEnrichmentProcessor)

    def test_all_stages_have_process_method(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """All stages should expose a process(poster_id) method."""
        from local_pulse.pipeline.enrichment.wiring import (
            build_deep_enrichment_processor,
            build_pre_enrichment_processor,
        )

        pre = build_pre_enrichment_processor(mock_db_pool, mock_config)
        deep = build_deep_enrichment_processor(mock_db_pool, mock_config)
        compiler = build_compiler_stage_adapter(mock_db_pool, mock_config)

        assert callable(getattr(pre, "process", None))
        assert callable(getattr(deep, "process", None))
        assert callable(getattr(compiler, "process", None))

    def test_all_stages_have_stage_name(
        self, mock_db_pool: MagicMock, mock_config: MagicMock
    ) -> None:
        """All stages should have a stage_name property."""
        from local_pulse.pipeline.enrichment.wiring import (
            build_deep_enrichment_processor,
            build_pre_enrichment_processor,
        )

        pre = build_pre_enrichment_processor(mock_db_pool, mock_config)
        deep = build_deep_enrichment_processor(mock_db_pool, mock_config)
        compiler = build_compiler_stage_adapter(mock_db_pool, mock_config)

        assert pre.stage_name == "pre_enrichment"
        assert deep.stage_name == "deep_enrichment"
        assert compiler.stage_name == "compile"
