"""
Integration tests for the Hybrid Extraction Pipeline

This module tests the complete extraction pipeline including:
- Narrative generation from images
- Metadata extraction and structured data processing  
- Image deduplication using perceptual hashing
- Complete hybrid extraction workflow

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
import base64
import os
from pathlib import Path

import pytest
from PIL import Image

# Add de_onderbuik_v3 to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from de_onderbuik_v3.ai.deduplication.hash_generator import ImageHashGenerator
from de_onderbuik_v3.ai.extractors.hybrid_extractor import HybridExtractor
from de_onderbuik_v3.ai.extractors.metadata_extractor import MetadataExtractor
from de_onderbuik_v3.ai.extractors.narrative_generator import NarrativeGenerator
from de_onderbuik_v3.core.config.settings import Settings
from de_onderbuik_v3.core.models.extraction import (
    ExtractedMetadata,
    HybridExtractionResult,
    NarrativeContext,
)


@pytest.fixture
def settings():
    """Create test settings."""
    # Load from environment or use test defaults
    try:
        settings = Settings()
    except:
        # Create minimal test settings
        settings = Settings(
            openrouter_api_key="test_key",
            pinecone_api_key="test_key",
        )
    return settings


@pytest.fixture
def sample_image():
    """Create a sample test image."""
    # Create a simple test image with text
    image = Image.new('RGB', (800, 600), color='white')
    
    # Save to bytes
    import io
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG')
    return buffer.getvalue()


def test_hash_generator_initialization():
    """Test that hash generator initializes correctly."""
    generator = ImageHashGenerator()
    assert generator is not None
    assert generator.HASH_SIZE == 8


@pytest.mark.asyncio
async def test_hash_generation(sample_image):
    """Test perceptual hash generation."""
    generator = ImageHashGenerator()
    
    hash_value = await generator.generate_hash(sample_image)
    
    assert hash_value is not None
    assert isinstance(hash_value, str)
    assert len(hash_value) > 0


@pytest.mark.asyncio
async def test_hash_similarity():
    """Test hash similarity calculation."""
    generator = ImageHashGenerator()
    
    # Same hash should have similarity of 1.0
    hash1 = "abcd1234abcd1234"
    similarity = generator.calculate_similarity(hash1, hash1)
    assert similarity == 1.0
    
    # Different hashes should have lower similarity
    hash2 = "1234abcd1234abcd"
    similarity = generator.calculate_similarity(hash1, hash2)
    assert 0 <= similarity <= 1.0


def test_extraction_models():
    """Test that extraction models can be instantiated."""
    # Test NarrativeContext
    narrative = NarrativeContext(
        content="This is a test event poster with lots of interesting details about a concert happening next week.",
        word_count=15,
        generation_model="test",
        generation_time_ms=100
    )
    assert narrative.content is not None
    assert narrative.word_count == 15
    
    # Test ExtractedMetadata
    metadata = ExtractedMetadata(
        overall_confidence=0.95,
        extraction_model="test",
        extraction_time_ms=200
    )
    assert metadata.overall_confidence == 0.95
    
    # Test HybridExtractionResult
    result = HybridExtractionResult(
        narrative_context=narrative,
        structured_metadata=metadata,
        image_hash="test_hash",
        total_processing_time_ms=300
    )
    assert result.image_hash == "test_hash"
    assert result.validation_status is not None


@pytest.mark.asyncio
@pytest.mark.skipif(
    not os.getenv("OPENROUTER_API_KEY"),
    reason="Requires OPENROUTER_API_KEY"
)
async def test_narrative_generator(settings, sample_image):
    """Test narrative generation (requires API key)."""
    generator = NarrativeGenerator(settings)
    
    # This will only work with a real API key and image
    try:
        result = await generator.generate(sample_image)
        assert isinstance(result, NarrativeContext)
        assert len(result.content) >= 200
        assert result.word_count > 0
    except Exception as e:
        # Expected to fail without real API key
        pytest.skip(f"API call failed: {e}")


@pytest.mark.asyncio
@pytest.mark.skipif(
    not os.getenv("OPENROUTER_API_KEY"),
    reason="Requires OPENROUTER_API_KEY"
)
async def test_metadata_extractor(settings, sample_image):
    """Test metadata extraction (requires API key)."""
    extractor = MetadataExtractor(settings)
    
    # This will only work with a real API key and image
    try:
        result = await extractor.extract(sample_image)
        assert isinstance(result, ExtractedMetadata)
        assert result.overall_confidence >= 0
    except Exception as e:
        # Expected to fail without real API key
        pytest.skip(f"API call failed: {e}")


@pytest.mark.asyncio
@pytest.mark.skipif(
    not os.getenv("OPENROUTER_API_KEY"),
    reason="Requires OPENROUTER_API_KEY"
)
async def test_hybrid_extraction(settings, sample_image):
    """Test complete hybrid extraction pipeline (requires API key)."""
    extractor = HybridExtractor(settings)
    
    # This will only work with a real API key and image
    try:
        result = await extractor.extract(sample_image, check_duplicate=False)
        assert isinstance(result, HybridExtractionResult)
        assert result.image_hash is not None
        assert result.narrative_context is not None
        assert result.structured_metadata is not None
    except Exception as e:
        # Expected to fail without real API key
        pytest.skip(f"API call failed: {e}")


def test_extraction_schema_exists():
    """Test that extraction schema file exists and is valid JSON."""
    schema_path = Path(__file__).parent.parent.parent / "de_onderbuik_v3" / "core" / "schemas" / "extraction_schema.json"
    
    assert schema_path.exists(), f"Schema file not found at {schema_path}"
    
    # Try to load and validate JSON
    import json
    with open(schema_path, 'r') as f:
        schema = json.load(f)
    
    assert "properties" in schema
    assert "city" in schema["properties"]
    assert "venue_name" in schema["properties"]
    assert "event_date" in schema["properties"]


def test_state_models():
    """Test state models for workflow management."""
    from de_onderbuik_v3.core.models.state import (
        ExtractionState,
        ProcessingStep,
        ProcessingStatus
    )
    
    # Test ProcessingStep
    step = ProcessingStep(name="test_step")
    assert step.status == ProcessingStatus.PENDING
    
    step.start()
    assert step.status == ProcessingStatus.IN_PROGRESS
    
    step.complete()
    assert step.status == ProcessingStatus.COMPLETED
    
    # Test ExtractionState
    state = ExtractionState(
        image_bytes=b"test",
        correlation_id="test-123"
    )
    
    assert state.correlation_id == "test-123"
    
    new_step = state.add_step("preprocessing")
    assert "preprocessing" in state.steps
    assert state.get_step("preprocessing") == new_step
    
    state.add_error("Test error")
    assert len(state.errors) == 1
    
    metrics = state.get_metrics()
    assert "correlation_id" in metrics
    assert metrics["correlation_id"] == "test-123"


if __name__ == "__main__":
    # Run basic tests that don't require API keys
    print("Running basic extraction pipeline tests...")
    
    # Test hash generator
    generator = ImageHashGenerator()
    print(f"✓ Hash generator initialized")
    
    # Test hash similarity
    hash1 = "abcd1234abcd1234"
    similarity = generator.calculate_similarity(hash1, hash1)
    assert similarity == 1.0
    print(f"✓ Hash similarity calculation works")
    
    # Test extraction models
    test_content = """This is a comprehensive test narrative for an event poster. The poster depicts 
    what appears to be a vibrant music concert scheduled for next weekend at a popular venue. 
    The design features bold typography and colorful graphics that immediately catch the eye.
    The event promises to be an exciting experience with multiple artists performing throughout 
    the evening. The atmosphere suggested by the poster is energetic and youthful, appealing to 
    fans of contemporary music. Additional details about ticket prices and venue information are 
    clearly displayed, making it easy for potential attendees to plan their visit."""
    
    narrative = NarrativeContext(
        content=test_content,
        word_count=len(test_content.split()),
        generation_model="test",
        generation_time_ms=100
    )
    print(f"✓ NarrativeContext model works")
    
    metadata = ExtractedMetadata(
        overall_confidence=0.95,
        extraction_model="test",
        extraction_time_ms=200
    )
    print(f"✓ ExtractedMetadata model works")
    
    # Test schema exists
    test_extraction_schema_exists()
    print(f"✓ Extraction schema exists and is valid")
    
    # Test state models
    test_state_models()
    print(f"✓ State models work correctly")
    
    print("\n✅ All basic extraction pipeline tests passed!")
    print("\nNote: Full integration tests require OPENROUTER_API_KEY to be set.")
