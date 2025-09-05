"""
Unit tests for ContextDocument model

This module tests the ContextDocument model to ensure proper validation,
serialization, and business logic as specified in Phase 1.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import hashlib
from datetime import datetime

import numpy as np
import pytest

from de_onderbuik_v4.core.models import ContextDocument, SourceType


def test_context_document_creation():
    """Test basic ContextDocument creation with valid data."""
    # Create normalized embedding vector
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    doc = ContextDocument(
        content="This is a test event description that is long enough to pass validation requirements.",
        embeddings=embedding,
        source_type=SourceType.POSTER,
        source_refs=["poster_001.jpg"]
    )
    
    assert doc.id is not None
    assert doc.content_hash is not None
    assert doc.enrichment_count == 0
    assert doc.source_type == "poster"
    assert len(doc.source_refs) == 1
    assert doc.created_at is not None


def test_content_validation():
    """Test content validation rules."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    # Test too short content
    with pytest.raises(ValueError, match="at least 50 characters"):
        ContextDocument(
            content="Too short",
            embeddings=embedding,
            source_type=SourceType.POSTER
        )
    
    # Test whitespace-only content
    with pytest.raises(ValueError, match="at least 50 characters"):
        ContextDocument(
            content=" " * 100,
            embeddings=embedding,
            source_type=SourceType.POSTER
        )
    
    # Test content at minimum length
    min_content = "x" * 50
    doc = ContextDocument(
        content=min_content,
        embeddings=embedding,
        source_type=SourceType.POSTER
    )
    assert len(doc.content) == 50


def test_embedding_validation():
    """Test embedding dimension and normalization validation."""
    valid_content = "This is a valid test event description with enough characters to pass validation."
    
    # Test wrong dimensions
    with pytest.raises(ValueError, match="exactly 768 dimensions"):
        ContextDocument(
            content=valid_content,
            embeddings=[0.1] * 512,  # Wrong dimension
            source_type=SourceType.POSTER
        )
    
    # Test non-normalized embeddings
    with pytest.raises(ValueError, match="L2 normalized"):
        ContextDocument(
            content=valid_content,
            embeddings=[0.5] * 768,  # Not normalized
            source_type=SourceType.POSTER
        )
    
    # Test properly normalized embeddings
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    doc = ContextDocument(
        content=valid_content,
        embeddings=embedding,
        source_type=SourceType.POSTER
    )
    
    # Verify normalization
    norm = np.linalg.norm(doc.embeddings)
    assert abs(norm - 1.0) < 0.01


def test_content_hash_generation():
    """Test automatic content hash generation."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    content = "This is a test event at Paradiso featuring amazing artists and great music."
    
    doc = ContextDocument(
        content=content,
        embeddings=embedding,
        source_type=SourceType.POSTER
    )
    
    expected_hash = hashlib.sha256(content.encode()).hexdigest()
    assert doc.content_hash == expected_hash
    
    # Test with pre-provided hash
    custom_hash = "custom_hash_value"
    doc2 = ContextDocument(
        content=content,
        content_hash=custom_hash,
        embeddings=embedding,
        source_type=SourceType.POSTER
    )
    assert doc2.content_hash == custom_hash


def test_source_type_enum():
    """Test source type enumeration."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    content = "Valid content for testing source types in the context document model."
    
    for source_type in [SourceType.POSTER, SourceType.SCRAPE, 
                        SourceType.MANUAL, SourceType.ENRICHMENT]:
        doc = ContextDocument(
            content=content,
            embeddings=embedding,
            source_type=source_type
        )
        assert doc.source_type == source_type.value


def test_to_pinecone_format():
    """Test conversion to Pinecone upsert format."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    content = "This is a test event at Melkweg on March 15th featuring The National. " * 5
    
    doc = ContextDocument(
        content=content,
        embeddings=embedding,
        source_type=SourceType.POSTER,
        enrichment_count=2
    )
    
    pinecone_data = doc.to_pinecone_format()
    
    assert pinecone_data["id"] == doc.id
    assert pinecone_data["values"] == embedding
    assert "metadata" in pinecone_data
    
    metadata = pinecone_data["metadata"]
    assert metadata["content_preview"] == doc.content[:1000]  # Use doc.content as it may be trimmed
    assert metadata["doc_type"] == "poster"
    assert metadata["enrichment_count"] == 2
    assert metadata["content_hash"] == doc.content_hash
    assert "created_at" in metadata


def test_increment_enrichment():
    """Test enrichment count increment functionality."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    doc = ContextDocument(
        content="Test content for enrichment tracking in the context document model.",
        embeddings=embedding,
        source_type=SourceType.POSTER
    )
    
    assert doc.enrichment_count == 0
    assert doc.updated_at is None
    
    doc.increment_enrichment()
    assert doc.enrichment_count == 1
    assert doc.updated_at is not None
    
    first_update = doc.updated_at
    doc.increment_enrichment()
    assert doc.enrichment_count == 2
    assert doc.updated_at > first_update


def test_add_source_ref():
    """Test adding source references."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    doc = ContextDocument(
        content="Test content for source reference tracking in the document model.",
        embeddings=embedding,
        source_type=SourceType.POSTER
    )
    
    assert len(doc.source_refs) == 0
    
    doc.add_source_ref("source1.jpg")
    assert len(doc.source_refs) == 1
    assert "source1.jpg" in doc.source_refs
    
    # Test duplicate prevention
    doc.add_source_ref("source1.jpg")
    assert len(doc.source_refs) == 1
    
    doc.add_source_ref("source2.jpg")
    assert len(doc.source_refs) == 2
    assert "source2.jpg" in doc.source_refs


def test_source_refs_validation():
    """Test source references validation."""
    embedding = np.random.rand(768)
    embedding = (embedding / np.linalg.norm(embedding)).tolist()
    
    # Test empty source ref
    with pytest.raises(ValueError, match="non-empty strings"):
        ContextDocument(
            content="Test content for source reference validation in the model.",
            embeddings=embedding,
            source_type=SourceType.POSTER,
            source_refs=["valid_ref", ""]
        )
    
    # Test whitespace-only source ref
    with pytest.raises(ValueError, match="non-empty strings"):
        ContextDocument(
            content="Test content for source reference validation in the model.",
            embeddings=embedding,
            source_type=SourceType.POSTER,
            source_refs=["valid_ref", "   "]
        )
