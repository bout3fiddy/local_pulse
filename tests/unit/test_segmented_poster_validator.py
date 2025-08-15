"""
Unit Tests for Segmented Poster Validator

Comprehensive test suite for the segmented poster validation system,
covering quality validation, perceptual hashing, duplicate detection,
and image enhancement functionality.

@author: AI Assistant
@version: 1.0.0  
@since: 2024-12
"""

import pytest
import numpy as np
import cv2
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import Dict, Any
import tempfile
import os

# Import the components we're testing
from app.validators.segmented_poster_validator import (
    SegmentedPosterValidator,
    ValidationConfig,
    ValidationResult
)
from app.validators.segmented_hash_database import (
    InMemorySegmentedHashDatabase,
    SimilarPosterMatch
)


class TestValidationConfig:
    """Test ValidationConfig dataclass functionality."""
    
    def test_default_config_creation(self):
        """Test creating ValidationConfig with default values."""
        config = ValidationConfig()
        
        assert config.MIN_POSTER_SIZE == 200
        assert config.MAX_POSTER_SIZE == 4000
        assert config.MIN_ASPECT_RATIO == 0.3
        assert config.MAX_ASPECT_RATIO == 3.0
        assert config.BLUR_THRESHOLD == 80.0
        assert config.CONTRAST_THRESHOLD == 40
        assert config.MIN_TEXT_DENSITY_SCORE == 0.2
        assert config.POSTER_PHASH_TOLERANCE == 3
        assert config.HASH_SIZE == 8
        assert config.ENABLE_ENHANCEMENT is True
        assert config.TARGET_POSTER_SIZE == 1024
        assert config.VALIDATION_TIMEOUT == 30.0
        assert config.LOG_DETAILED_METRICS is False
    
    def test_custom_config_creation(self):
        """Test creating ValidationConfig with custom values."""
        config = ValidationConfig(
            MIN_POSTER_SIZE=100,
            BLUR_THRESHOLD=50.0,
            ENABLE_ENHANCEMENT=False,
            LOG_DETAILED_METRICS=True
        )
        
        assert config.MIN_POSTER_SIZE == 100
        assert config.BLUR_THRESHOLD == 50.0
        assert config.ENABLE_ENHANCEMENT is False
        assert config.LOG_DETAILED_METRICS is True
        # Defaults should still apply for other values
        assert config.MAX_POSTER_SIZE == 4000
        assert config.HASH_SIZE == 8


class TestSegmentedPosterValidator:
    """Test SegmentedPosterValidator functionality."""
    
    @pytest.fixture
    def mock_hash_database(self):
        """Create a mock hash database for testing."""
        return AsyncMock(spec=InMemorySegmentedHashDatabase)
    
    @pytest.fixture
    def validator_config(self):
        """Create test configuration."""
        return ValidationConfig(
            MIN_POSTER_SIZE=100,
            MAX_POSTER_SIZE=2000,
            BLUR_THRESHOLD=50.0,
            CONTRAST_THRESHOLD=30,
            MIN_TEXT_DENSITY_SCORE=0.1,
            POSTER_PHASH_TOLERANCE=3,
            ENABLE_ENHANCEMENT=True,
            LOG_DETAILED_METRICS=True
        )
    
    @pytest.fixture
    def validator(self, mock_hash_database, validator_config):
        """Create SegmentedPosterValidator instance for testing."""
        return SegmentedPosterValidator(
            hash_database=mock_hash_database,
            config=validator_config
        )
    
    @pytest.fixture
    def sample_poster_image(self):
        """Create a sample poster image for testing."""
        # Create a synthetic poster-like image
        image = np.zeros((800, 600, 3), dtype=np.uint8)
        
        # Add some poster-like content
        # Background
        image[:, :] = (240, 240, 240)  # Light gray background
        
        # Title area (dark text simulation)
        cv2.rectangle(image, (50, 100), (550, 200), (50, 50, 50), -1)
        
        # Content area with some text-like patterns
        for i in range(5):
            y = 250 + i * 40
            cv2.rectangle(image, (100, y), (500, y + 20), (80, 80, 80), -1)
        
        # Add some noise for realism
        noise = np.random.randint(0, 20, image.shape, dtype=np.uint8)
        image = cv2.addWeighted(image, 0.95, noise, 0.05, 0)
        
        return image
    
    @pytest.fixture 
    def poor_quality_image(self):
        """Create a poor quality image for testing validation failures."""
        # Very small, blurry, low contrast image
        image = np.ones((50, 50, 3), dtype=np.uint8) * 128  # Gray image
        
        # Add minimal blur
        image = cv2.GaussianBlur(image, (15, 15), 5)
        
        return image
    
    @pytest.fixture
    def source_metadata(self):
        """Create sample source metadata."""
        return {
            "source_image_hash": "sample_hash_123",
            "detection_confidence": 0.9,
            "poster_index": 0,
            "bbox_coordinates": {"x1": 100, "y1": 100, "x2": 500, "y2": 400},
            "processing_timestamp": 1234567890.0
        }
    
    def test_validator_initialization(self, mock_hash_database, validator_config):
        """Test validator initialization."""
        validator = SegmentedPosterValidator(
            hash_database=mock_hash_database,
            config=validator_config
        )
        
        assert validator.config == validator_config
        assert validator.hash_database == mock_hash_database
        assert validator._validation_stats["total_validated"] == 0
        assert validator._validation_stats["passed_validation"] == 0
    
    def test_validate_poster_quality_success(self, validator, sample_poster_image):
        """Test successful poster quality validation."""
        result = validator._validate_poster_quality(sample_poster_image)
        
        assert result["is_valid"] is True
        assert result["failed_check"] is None
        assert "metrics" in result
        
        metrics = result["metrics"]
        assert "width" in metrics
        assert "height" in metrics
        assert "aspect_ratio" in metrics
        assert "blur_score" in metrics
        assert "contrast" in metrics
        
        # Check reasonable values
        assert metrics["width"] == 600
        assert metrics["height"] == 800
        assert 0.5 < metrics["aspect_ratio"] < 1.0  # Portrait-ish
        assert metrics["blur_score"] > 50.0  # Should be sharp enough
        assert metrics["contrast"] > 30  # Should have decent contrast
    
    def test_validate_poster_quality_failure(self, validator, poor_quality_image):
        """Test poster quality validation failure scenarios."""
        result = validator._validate_poster_quality(poor_quality_image)
        
        assert result["is_valid"] is False
        assert result["failed_check"] is not None
        assert result["reason"] is not None
        
        # Should fail on size (50x50 is below MIN_POSTER_SIZE of 100)
        assert "too small" in result["reason"].lower()
    
    def test_calculate_poster_phash(self, validator, sample_poster_image):
        """Test perceptual hash calculation."""
        phash = validator._calculate_poster_phash(sample_poster_image)
        
        assert isinstance(phash, str)
        assert len(phash) > 0
        
        # Hash should be consistent for same image
        phash2 = validator._calculate_poster_phash(sample_poster_image)
        assert phash == phash2
    
    def test_calculate_poster_phash_different_images(self, validator):
        """Test that different images produce different hashes."""
        image1 = np.zeros((400, 400, 3), dtype=np.uint8)
        image2 = np.ones((400, 400, 3), dtype=np.uint8) * 255
        
        hash1 = validator._calculate_poster_phash(image1)
        hash2 = validator._calculate_poster_phash(image2)
        
        assert hash1 != hash2
    
    def test_enhance_poster_image(self, validator, sample_poster_image):
        """Test poster image enhancement."""
        enhanced = validator._enhance_poster_image(sample_poster_image)
        
        assert enhanced is not None
        assert enhanced.shape == sample_poster_image.shape
        assert not np.array_equal(enhanced, sample_poster_image)  # Should be different
    
    def test_calculate_text_density(self, validator, sample_poster_image):
        """Test text density calculation."""
        density_score = validator._calculate_text_density(sample_poster_image)
        
        assert isinstance(density_score, float)
        assert 0.0 <= density_score <= 1.0
        
        # Our sample image has text-like content, should score reasonably
        assert density_score > 0.1
    
    def test_calculate_text_density_empty_image(self, validator):
        """Test text density on empty image."""
        empty_image = np.zeros((400, 400, 3), dtype=np.uint8)
        density_score = validator._calculate_text_density(empty_image)
        
        assert density_score == 0.0  # No text content
    
    @pytest.mark.asyncio
    async def test_check_duplicate_poster_no_duplicates(self, validator):
        """Test duplicate checking when no duplicates exist."""
        validator.hash_database.find_similar_poster_segments.return_value = []
        
        is_duplicate = await validator._check_duplicate_poster(
            "test_hash_123", {"source_image_hash": "source_123"}
        )
        
        assert is_duplicate is False
        validator.hash_database.find_similar_poster_segments.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_check_duplicate_poster_with_duplicates(self, validator):
        """Test duplicate checking when duplicates exist."""
        similar_matches = [
            SimilarPosterMatch(
                hash="similar_hash",
                distance=2,
                source_image_hash="other_source",
                detection_confidence=0.8,
                quality_score=0.9,
                created_at=None,
                poster_index=0
            )
        ]
        validator.hash_database.find_similar_poster_segments.return_value = similar_matches
        
        is_duplicate = await validator._check_duplicate_poster(
            "test_hash_123", {"source_image_hash": "source_123"}
        )
        
        assert is_duplicate is True
    
    @pytest.mark.asyncio
    async def test_validate_segmented_poster_success(self, validator, sample_poster_image, source_metadata):
        """Test successful segmented poster validation."""
        # Mock dependencies
        validator.hash_database.find_similar_poster_segments.return_value = []
        validator.hash_database.store_segmented_poster_hash.return_value = True
        
        result = await validator.validate_segmented_poster(sample_poster_image, source_metadata)
        
        assert isinstance(result, ValidationResult)
        assert result.is_valid is True
        assert result.is_duplicate is False
        assert result.enhanced_image is not None  # Enhancement enabled
        assert result.perceptual_hash != ""
        assert result.validation_step_failed is None
        assert result.validation_time_ms > 0
        
        # Check quality metrics
        assert "width" in result.quality_metrics
        assert "height" in result.quality_metrics
        assert "text_density_score" in result.quality_metrics
    
    @pytest.mark.asyncio
    async def test_validate_segmented_poster_quality_failure(self, validator, poor_quality_image, source_metadata):
        """Test validation failure due to poor quality."""
        result = await validator.validate_segmented_poster(poor_quality_image, source_metadata)
        
        assert isinstance(result, ValidationResult)
        assert result.is_valid is False
        assert result.enhanced_image is None
        assert result.validation_step_failed is not None
        assert "quality_check" in result.validation_step_failed
    
    @pytest.mark.asyncio
    async def test_validate_segmented_poster_duplicate(self, validator, sample_poster_image, source_metadata):
        """Test validation with duplicate detection."""
        # Mock duplicate detection
        similar_matches = [
            SimilarPosterMatch(
                hash="similar_hash",
                distance=1,
                source_image_hash="other_source",
                detection_confidence=0.8,
                quality_score=0.9,
                created_at=None,
                poster_index=0
            )
        ]
        validator.hash_database.find_similar_poster_segments.return_value = similar_matches
        
        result = await validator.validate_segmented_poster(sample_poster_image, source_metadata)
        
        assert isinstance(result, ValidationResult)
        assert result.is_valid is True  # Valid but duplicate
        assert result.is_duplicate is True
        assert result.perceptual_hash != ""
    
    @pytest.mark.asyncio
    async def test_validate_segmented_poster_invalid_input(self, validator, source_metadata):
        """Test validation with invalid input."""
        with pytest.raises(ValueError):
            await validator.validate_segmented_poster(None, source_metadata)
        
        with pytest.raises(ValueError):
            empty_array = np.array([])
            await validator.validate_segmented_poster(empty_array, source_metadata)
    
    @pytest.mark.asyncio
    async def test_validate_segmented_poster_timeout(self, validator, sample_poster_image, source_metadata):
        """Test validation timeout handling."""
        # Create config with very short timeout
        short_timeout_config = ValidationConfig(VALIDATION_TIMEOUT=0.001)  # 1ms timeout
        validator.config = short_timeout_config
        
        result = await validator.validate_segmented_poster(sample_poster_image, source_metadata)
        
        assert isinstance(result, ValidationResult)
        assert result.is_valid is False
        assert result.validation_step_failed == "timeout"
    
    def test_get_validation_stats(self, validator):
        """Test validation statistics retrieval."""
        # Simulate some validation runs by updating internal stats
        validator._validation_stats["total_validated"] = 10
        validator._validation_stats["passed_validation"] = 7
        validator._validation_stats["failed_validation"] = 3
        validator._validation_stats["duplicates_found"] = 2
        validator._validation_stats["enhanced_images"] = 5
        
        stats = validator.get_validation_stats()
        
        assert stats["total_validated"] == 10
        assert stats["passed_validation"] == 7
        assert stats["failed_validation"] == 3
        assert stats["duplicates_found"] == 2
        assert stats["enhanced_images"] == 5
        assert stats["success_rate"] == 0.7
        assert stats["duplicate_rate"] == 0.2
        assert stats["enhancement_rate"] == 0.5
    
    def test_get_processor_config(self, validator, validator_config):
        """Test processor configuration retrieval."""
        config = validator.get_processor_config()
        
        assert config == validator_config


class TestValidationResult:
    """Test ValidationResult dataclass functionality."""
    
    def test_validation_result_creation(self):
        """Test creating ValidationResult with all fields."""
        quality_metrics = {"blur_score": 100.0, "contrast": 80}
        metadata = {"test": "data"}
        enhanced_image = np.zeros((100, 100, 3), dtype=np.uint8)
        
        result = ValidationResult(
            is_valid=True,
            enhanced_image=enhanced_image,
            perceptual_hash="abc123",
            is_duplicate=False,
            quality_metrics=quality_metrics,
            validation_step_failed=None,
            processing_metadata=metadata,
            validation_time_ms=150.5
        )
        
        assert result.is_valid is True
        assert np.array_equal(result.enhanced_image, enhanced_image)
        assert result.perceptual_hash == "abc123"
        assert result.is_duplicate is False
        assert result.quality_metrics == quality_metrics
        assert result.validation_step_failed is None
        assert result.processing_metadata == metadata
        assert result.validation_time_ms == 150.5
    
    def test_validation_result_failed(self):
        """Test creating failed ValidationResult."""
        result = ValidationResult(
            is_valid=False,
            enhanced_image=None,
            perceptual_hash="",
            is_duplicate=False,
            quality_metrics={},
            validation_step_failed="blur_check",
            processing_metadata={},
            validation_time_ms=25.0
        )
        
        assert result.is_valid is False
        assert result.enhanced_image is None
        assert result.perceptual_hash == ""
        assert result.validation_step_failed == "blur_check"


class TestIntegrationScenarios:
    """Integration-style tests combining multiple components."""
    
    @pytest.fixture
    def full_validator_setup(self):
        """Set up complete validator with in-memory database."""
        hash_db = InMemorySegmentedHashDatabase()
        config = ValidationConfig(LOG_DETAILED_METRICS=True)
        validator = SegmentedPosterValidator(hash_database=hash_db, config=config)
        return validator, hash_db
    
    @pytest.mark.asyncio
    async def test_end_to_end_validation_workflow(self, full_validator_setup):
        """Test complete validation workflow from start to finish."""
        validator, hash_db = full_validator_setup
        
        # Initialize database
        await hash_db.initialize_database()
        
        # Create test image
        test_image = np.random.randint(0, 255, (600, 400, 3), dtype=np.uint8)
        # Add some structured content to pass validation
        cv2.rectangle(test_image, (50, 50), (350, 200), (100, 100, 100), -1)
        cv2.rectangle(test_image, (100, 250), (300, 350), (150, 150, 150), -1)
        
        source_metadata = {
            "source_image_hash": "test_source_123",
            "detection_confidence": 0.85,
            "poster_index": 0
        }
        
        # First validation - should succeed and store hash
        result1 = await validator.validate_segmented_poster(test_image, source_metadata)
        
        assert result1.is_valid is True
        assert result1.is_duplicate is False
        assert result1.perceptual_hash != ""
        
        # Second validation with same image - should detect duplicate
        result2 = await validator.validate_segmented_poster(test_image, source_metadata)
        
        assert result2.is_valid is True
        assert result2.is_duplicate is True
        assert result2.perceptual_hash == result1.perceptual_hash
        
        # Check database analytics
        analytics = await hash_db.get_poster_analytics()
        assert analytics["total_posters"] == 1  # Only stored once due to duplicate filtering
        
        # Check validator statistics
        stats = validator.get_validation_stats()
        assert stats["total_validated"] == 2
        assert stats["passed_validation"] == 2
        assert stats["duplicates_found"] == 1
    
    @pytest.mark.asyncio
    async def test_performance_validation_batch(self, full_validator_setup):
        """Test validation performance with batch of images."""
        validator, hash_db = full_validator_setup
        await hash_db.initialize_database()
        
        # Create batch of different test images
        images = []
        for i in range(5):
            img = np.random.randint(0, 255, (500, 400, 3), dtype=np.uint8)
            # Add unique pattern to each
            cv2.circle(img, (200 + i * 20, 200), 50, (255, 255, 255), -1)
            images.append(img)
        
        # Validate all images
        results = []
        start_time = asyncio.get_event_loop().time()
        
        for i, img in enumerate(images):
            metadata = {"source_image_hash": f"batch_source_{i}", "poster_index": i}
            result = await validator.validate_segmented_poster(img, metadata)
            results.append(result)
        
        end_time = asyncio.get_event_loop().time()
        total_time = (end_time - start_time) * 1000  # Convert to ms
        
        # Check all succeeded
        assert all(r.is_valid for r in results)
        assert all(not r.is_duplicate for r in results)  # All should be unique
        
        # Performance check - should process reasonably fast
        avg_time_per_image = total_time / len(images)
        assert avg_time_per_image < 1000  # Less than 1 second per image
        
        # Check statistics
        stats = validator.get_validation_stats()
        assert stats["total_validated"] == 5
        assert stats["passed_validation"] == 5
        assert stats["duplicates_found"] == 0


if __name__ == "__main__":
    # Allow running tests directly
    pytest.main([__file__])
