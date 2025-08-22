"""
Unit tests for the cache service.

Tests the Firestore caching functionality for venues and artists
with mocked Firestore client operations.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from datetime import datetime

from local_pulse.services.enrichment.cache_service import CacheService
from local_pulse.data.schemas import CachedVenue, CachedArtist, EnrichmentStatus


@pytest.fixture
def mock_firestore_doc():
    """Mock Firestore document."""
    mock_doc = MagicMock()
    mock_doc.exists = True
    mock_doc.to_dict.return_value = {
        "name": "Test Venue",
        "city": "Amsterdam",
        "enrichment_status": "success",
        "address": "Test Street 123",
        "googleMapsUrl": "https://maps.google.com/test",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    return mock_doc


@pytest.fixture
def mock_firestore_client():
    """Mock Firestore client for cache service testing."""
    mock_client = MagicMock()
    mock_collection = MagicMock()
    mock_document = MagicMock()
    
    mock_client.collection.return_value = mock_collection
    mock_collection.document.return_value = mock_document
    
    return mock_client


@pytest.fixture
def cache_service(mock_firestore_client):
    """Cache service instance with mocked Firestore client."""
    return CacheService(firestore_client=mock_firestore_client)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_cached_venue_exists(cache_service, mock_firestore_client, mock_firestore_doc):
    """Test retrieving an existing cached venue."""
    # Setup
    mock_firestore_client.collection().document().get.return_value = mock_firestore_doc
    
    # Execute
    result = await cache_service.get_cached_venue("Test Venue", "Amsterdam")
    
    # Assert
    assert result is not None
    assert isinstance(result, CachedVenue)
    assert result.name == "Test Venue"
    assert result.city == "Amsterdam"
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    assert result.address == "Test Street 123"
    
    # Verify Firestore calls
    mock_firestore_client.collection.assert_called_with("cached_venues")
    mock_firestore_client.collection().document.assert_called_with("test venue_amsterdam")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_cached_venue_not_exists(cache_service, mock_firestore_client):
    """Test retrieving a non-existent cached venue."""
    # Setup
    mock_doc = MagicMock()
    mock_doc.exists = False
    mock_firestore_client.collection().document().get.return_value = mock_doc
    
    # Execute
    result = await cache_service.get_cached_venue("Nonexistent Venue", "Amsterdam")
    
    # Assert
    assert result is None


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_cached_artist_exists(cache_service, mock_firestore_client):
    """Test retrieving an existing cached artist."""
    # Setup
    mock_doc = MagicMock()
    mock_doc.exists = True
    mock_doc.to_dict.return_value = {
        "name": "Test Artist",
        "enrichment_status": "success",
        "genres": ["electronic", "techno"],
        "social_link": "https://soundcloud.com/testartist",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    mock_firestore_client.collection().document().get.return_value = mock_doc
    
    # Execute
    result = await cache_service.get_cached_artist("Test Artist")
    
    # Assert
    assert result is not None
    assert isinstance(result, CachedArtist)
    assert result.name == "Test Artist"
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    assert result.genres == ["electronic", "techno"]
    
    # Verify Firestore calls
    mock_firestore_client.collection.assert_called_with("cached_artists")
    mock_firestore_client.collection().document.assert_called_with("test artist")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_cached_artist_not_exists(cache_service, mock_firestore_client):
    """Test retrieving a non-existent cached artist."""
    # Setup
    mock_doc = MagicMock()
    mock_doc.exists = False
    mock_firestore_client.collection().document().get.return_value = mock_doc
    
    # Execute
    result = await cache_service.get_cached_artist("Nonexistent Artist")
    
    # Assert
    assert result is None


@pytest.mark.unit
@pytest.mark.asyncio
async def test_cache_venue(cache_service, mock_firestore_client):
    """Test caching a venue."""
    # Setup
    venue = CachedVenue(
        name="New Venue",
        city="Rotterdam",
        enrichment_status=EnrichmentStatus.SUCCESS,
        address="New Street 456",
        googleMapsUrl="https://maps.google.com/new"
    )
    
    # Execute
    result = await cache_service.cache_venue(venue)
    
    # Assert
    assert result is True
    
    # Verify Firestore calls
    mock_firestore_client.collection.assert_called_with("cached_venues")
    mock_firestore_client.collection().document.assert_called_with("new venue_rotterdam")
    mock_firestore_client.collection().document().set.assert_called_once()
    
    # Check the data that was set
    call_args = mock_firestore_client.collection().document().set.call_args[0][0]
    assert call_args["name"] == "New Venue"
    assert call_args["city"] == "Rotterdam"
    assert call_args["enrichment_status"] == "success"
    assert "updated_at" in call_args


@pytest.mark.unit
@pytest.mark.asyncio
async def test_cache_artist(cache_service, mock_firestore_client):
    """Test caching an artist."""
    # Setup
    artist = CachedArtist(
        name="New Artist",
        enrichment_status=EnrichmentStatus.SUCCESS,
        genres=["house", "disco"],
        social_link="https://instagram.com/newartist"
    )
    
    # Execute
    result = await cache_service.cache_artist(artist)
    
    # Assert
    assert result is True
    
    # Verify Firestore calls
    mock_firestore_client.collection.assert_called_with("cached_artists")
    mock_firestore_client.collection().document.assert_called_with("new artist")
    mock_firestore_client.collection().document().set.assert_called_once()
    
    # Check the data that was set
    call_args = mock_firestore_client.collection().document().set.call_args[0][0]
    assert call_args["name"] == "New Artist"
    assert call_args["enrichment_status"] == "success"
    assert call_args["genres"] == ["house", "disco"]
    assert "updated_at" in call_args


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_venues_by_status(cache_service, mock_firestore_client):
    """Test retrieving venues by enrichment status."""
    # Setup
    mock_docs = [
        MagicMock(),
        MagicMock()
    ]
    mock_docs[0].to_dict.return_value = {
        "name": "Venue 1",
        "city": "Amsterdam",
        "enrichment_status": "not_found",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    mock_docs[1].to_dict.return_value = {
        "name": "Venue 2", 
        "city": "Rotterdam",
        "enrichment_status": "not_found",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    mock_query = MagicMock()
    mock_query.stream.return_value = mock_docs
    mock_firestore_client.collection().where.return_value = mock_query
    
    # Execute
    result = await cache_service.get_venues_by_status(EnrichmentStatus.NOT_FOUND)
    
    # Assert
    assert len(result) == 2
    assert all(isinstance(venue, CachedVenue) for venue in result)
    assert all(venue.enrichment_status == EnrichmentStatus.NOT_FOUND for venue in result)
    
    # Verify Firestore calls
    mock_firestore_client.collection.assert_called_with("cached_venues")
    mock_firestore_client.collection().where.assert_called_with("enrichment_status", "==", "not_found")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_artists_by_status(cache_service, mock_firestore_client):
    """Test retrieving artists by enrichment status."""
    # Setup
    mock_docs = [MagicMock()]
    mock_docs[0].to_dict.return_value = {
        "name": "Artist 1",
        "enrichment_status": "pending",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    mock_query = MagicMock()
    mock_query.stream.return_value = mock_docs
    mock_firestore_client.collection().where.return_value = mock_query
    
    # Execute
    result = await cache_service.get_artists_by_status(EnrichmentStatus.PENDING)
    
    # Assert
    assert len(result) == 1
    assert isinstance(result[0], CachedArtist)
    assert result[0].enrichment_status == EnrichmentStatus.PENDING
    
    # Verify Firestore calls
    mock_firestore_client.collection.assert_called_with("cached_artists")
    mock_firestore_client.collection().where.assert_called_with("enrichment_status", "==", "pending")


@pytest.mark.unit
def test_generate_venue_key(cache_service):
    """Test venue key generation."""
    key = cache_service._generate_venue_key("Test Venue", "Amsterdam")
    assert key == "test venue_amsterdam"
    
    # Test with extra spaces and mixed case
    key2 = cache_service._generate_venue_key("  Mixed Case Venue  ", "  ROTTERDAM  ")
    assert key2 == "mixed case venue_rotterdam"


@pytest.mark.unit
def test_generate_artist_key(cache_service):
    """Test artist key generation."""
    key = cache_service._generate_artist_key("Test Artist")
    assert key == "test artist"
    
    # Test with extra spaces and mixed case
    key2 = cache_service._generate_artist_key("  PLASTIC PERSOON  ")
    assert key2 == "plastic persoon"
