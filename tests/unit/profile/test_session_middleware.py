"""
Tests for SessionMiddleware - Session-based User Tracking

Purpose:
    Test suite for SessionMiddleware covering session creation,
    context injection, cookie handling, and request processing.

Test Coverage:
    - Session creation and retrieval
    - Cookie handling
    - Context injection
    - Request processing
    - Error handling

Navigation Guide:
    1. Setup and fixtures (lines 50-100)
    2. Session creation tests (lines 101-200)
    3. Context injection tests (lines 201-300)
    4. Cookie handling tests (lines 301-400)
    5. Error handling tests (lines 401-500)
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime
import uuid

from fastapi import Request, Response
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse
from starlette.types import Scope, Receive, Send

from de_onderbuik_v4.api.middleware.session import (
    SessionMiddleware,
    get_session_id,
    get_user_context,
    get_user_id,
    is_authenticated,
    require_session,
    get_current_user_context,
    get_current_session_id
)
from de_onderbuik_v4.core.profile.profile_manager import ProfileManager, UserContext, SessionData
from de_onderbuik_v4.core.models.user_model import UserModel, UserPreferences

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_profile_manager():
    """Mock profile manager."""
    manager = Mock(spec=ProfileManager)
    manager.get_session = Mock()
    manager.create_session = Mock()
    manager.get_user_context = Mock()
    manager.get_profile = AsyncMock()
    return manager

@pytest.fixture
def sample_session_data():
    """Sample session data."""
    return SessionData(
        session_id="session_test_123",
        user_id="usr_test_456",
        created_at=datetime.now(),
        last_activity=datetime.now(),
        ip_address="127.0.0.1",
        user_agent="TestAgent/1.0"
    )

@pytest.fixture
def sample_user_context():
    """Sample user context."""
    preferences = UserPreferences(language="en", city="Amsterdam")
    user = UserModel(
        id="usr_test_456",
        email="test@example.com",
        preferences=preferences
    )
    return UserContext(
        session_id="session_test_123",
        user_id="usr_test_456",
        profile=user,
        preferences=preferences,
        is_anonymous=False
    )

@pytest.fixture
def anonymous_user_context():
    """Anonymous user context."""
    return UserContext(
        session_id="session_anonymous",
        is_anonymous=True
    )

@pytest.fixture
def mock_request():
    """Mock FastAPI request."""
    request = Mock(spec=Request)
    request.cookies = {}
    request.headers = {}
    request.client = Mock()
    request.client.host = "127.0.0.1"
    request.state = Mock()
    return request

@pytest.fixture
def mock_response():
    """Mock FastAPI response."""
    response = Mock(spec=Response)
    response.set_cookie = Mock()
    return response

@pytest.fixture
def session_middleware(mock_profile_manager):
    """SessionMiddleware instance."""
    app = Mock()
    return SessionMiddleware(app, mock_profile_manager)

# ============================================================================
# SESSION CREATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_get_or_create_session_from_cookie(session_middleware, mock_request, sample_session_data):
    """Test getting session from cookie."""
    # Setup
    mock_request.cookies = {"onderbuik_session": "session_test_123"}
    session_middleware.profile_manager.get_session.return_value = sample_session_data
    
    # Execute
    session_id = await session_middleware._get_or_create_session(mock_request)
    
    # Assert
    assert session_id == "session_test_123"
    session_middleware.profile_manager.get_session.assert_called_once_with("session_test_123")

@pytest.mark.asyncio
async def test_get_or_create_session_from_header(session_middleware, mock_request, sample_session_data):
    """Test getting session from header."""
    # Setup
    mock_request.headers = {"x-session-id": "session_test_123"}
    session_middleware.profile_manager.get_session.return_value = sample_session_data
    
    # Execute
    session_id = await session_middleware._get_or_create_session(mock_request)
    
    # Assert
    assert session_id == "session_test_123"
    session_middleware.profile_manager.get_session.assert_called_once_with("session_test_123")

@pytest.mark.asyncio
async def test_get_or_create_session_create_new(session_middleware, mock_request):
    """Test creating new session when none exists."""
    # Setup
    session_middleware.profile_manager.get_session.return_value = None
    session_middleware.profile_manager.create_session.return_value = "session_new_456"
    
    # Execute
    session_id = await session_middleware._get_or_create_session(mock_request)
    
    # Assert
    assert session_id == "session_new_456"
    session_middleware.profile_manager.create_session.assert_called_once()

@pytest.mark.asyncio
async def test_get_or_create_session_invalid_existing(session_middleware, mock_request):
    """Test creating new session when existing session is invalid."""
    # Setup
    mock_request.cookies = {"onderbuik_session": "invalid_session"}
    session_middleware.profile_manager.get_session.return_value = None
    session_middleware.profile_manager.create_session.return_value = "session_new_789"
    
    # Execute
    session_id = await session_middleware._get_or_create_session(mock_request)
    
    # Assert
    assert session_id == "session_new_789"
    session_middleware.profile_manager.get_session.assert_called_once_with("invalid_session")
    session_middleware.profile_manager.create_session.assert_called_once()

# ============================================================================
# CONTEXT INJECTION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_inject_user_context_authenticated(session_middleware, mock_request, sample_user_context):
    """Test injecting context for authenticated user."""
    # Setup
    session_middleware.profile_manager.get_user_context.return_value = sample_user_context
    sample_user_context.user_id = "usr_test_456"
    session_middleware.profile_manager.get_profile.return_value = sample_user_context.profile
    
    # Execute
    context = await session_middleware._inject_user_context(mock_request, "session_test_123")
    
    # Assert
    assert context.session_id == "session_test_123"
    assert context.user_id == "usr_test_456"
    assert context.is_anonymous is False
    assert context.profile is not None
    session_middleware.profile_manager.get_profile.assert_called_once_with("usr_test_456")

@pytest.mark.asyncio
async def test_inject_user_context_anonymous(session_middleware, mock_request, anonymous_user_context):
    """Test injecting context for anonymous user."""
    # Setup
    session_middleware.profile_manager.get_user_context.return_value = anonymous_user_context
    
    # Execute
    context = await session_middleware._inject_user_context(mock_request, "session_anonymous")
    
    # Assert
    assert context.session_id == "session_anonymous"
    assert context.user_id is None
    assert context.is_anonymous is True
    assert context.profile is None
    session_middleware.profile_manager.get_profile.assert_not_called()

# ============================================================================
# COOKIE HANDLING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_set_session_cookie(session_middleware, mock_response):
    """Test setting session cookie on response."""
    # Execute
    await session_middleware._set_session_cookie(mock_response, "session_test_123")
    
    # Assert
    mock_response.set_cookie.assert_called_once_with(
        key="onderbuik_session",
        value="session_test_123",
        max_age=86400 * 30,  # 30 days
        secure=False,
        httponly=True,
        samesite='lax'
    )

def test_get_client_ip_forwarded_for(session_middleware, mock_request):
    """Test getting client IP from X-Forwarded-For header."""
    # Setup
    mock_request.headers = {"x-forwarded-for": "192.168.1.1, 10.0.0.1"}
    
    # Execute
    ip = session_middleware._get_client_ip(mock_request)
    
    # Assert
    assert ip == "192.168.1.1"

def test_get_client_ip_real_ip(session_middleware, mock_request):
    """Test getting client IP from X-Real-IP header."""
    # Setup
    mock_request.headers = {"x-real-ip": "192.168.1.2"}
    
    # Execute
    ip = session_middleware._get_client_ip(mock_request)
    
    # Assert
    assert ip == "192.168.1.2"

def test_get_client_ip_client_host(session_middleware, mock_request):
    """Test getting client IP from request.client.host."""
    # Setup
    mock_request.headers = {}
    mock_request.client.host = "127.0.0.1"
    
    # Execute
    ip = session_middleware._get_client_ip(mock_request)
    
    # Assert
    assert ip == "127.0.0.1"

def test_get_client_ip_none(session_middleware, mock_request):
    """Test getting client IP when none available."""
    # Setup
    mock_request.headers = {}
    mock_request.client = None
    
    # Execute
    ip = session_middleware._get_client_ip(mock_request)
    
    # Assert
    assert ip is None

# ============================================================================
# REQUEST PROCESSING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_dispatch_success(session_middleware, mock_request, mock_response, sample_user_context):
    """Test successful request dispatch."""
    # Setup
    call_next = AsyncMock(return_value=mock_response)
    session_middleware.profile_manager.get_session.return_value = SessionData(session_id="session_test")
    session_middleware.profile_manager.get_user_context.return_value = sample_user_context
    
    with patch.object(session_middleware, '_get_or_create_session', return_value="session_test"):
        with patch.object(session_middleware, '_inject_user_context', return_value=sample_user_context):
            with patch.object(session_middleware, '_set_session_cookie'):
                # Execute
                response = await session_middleware.dispatch(mock_request, call_next)
    
    # Assert
    assert response == mock_response
    assert mock_request.state.session_id == "session_test"
    assert mock_request.state.user_context == sample_user_context
    call_next.assert_called_once_with(mock_request)

@pytest.mark.asyncio
async def test_dispatch_error_handling(session_middleware, mock_request, mock_response):
    """Test error handling in dispatch."""
    # Setup
    call_next = AsyncMock(return_value=mock_response)
    
    with patch.object(session_middleware, '_get_or_create_session', side_effect=Exception("Test error")):
        # Execute
        response = await session_middleware.dispatch(mock_request, call_next)
    
    # Assert
    assert response == mock_response
    assert mock_request.state.session_id is None
    assert mock_request.state.user_context.is_anonymous is True
    call_next.assert_called_once_with(mock_request)

# ============================================================================
# HELPER FUNCTION TESTS
# ============================================================================

def test_get_session_id_success():
    """Test getting session ID from request state."""
    # Setup
    request = Mock()
    request.state.session_id = "session_test_123"
    
    # Execute
    session_id = get_session_id(request)
    
    # Assert
    assert session_id == "session_test_123"

def test_get_session_id_none():
    """Test getting session ID when none exists."""
    # Setup
    request = Mock()
    request.state = Mock()
    del request.state.session_id  # Simulate missing attribute
    
    # Execute
    session_id = get_session_id(request)
    
    # Assert
    assert session_id is None

def test_get_user_context_success(sample_user_context):
    """Test getting user context from request state."""
    # Setup
    request = Mock()
    request.state.user_context = sample_user_context
    
    # Execute
    context = get_user_context(request)
    
    # Assert
    assert context == sample_user_context

def test_get_user_context_default():
    """Test getting default user context when none exists."""
    # Setup
    request = Mock()
    request.state = Mock()
    del request.state.user_context  # Simulate missing attribute
    
    # Execute
    context = get_user_context(request)
    
    # Assert
    assert context.session_id == "anonymous"
    assert context.is_anonymous is True

def test_get_user_id_authenticated(sample_user_context):
    """Test getting user ID for authenticated user."""
    # Setup
    request = Mock()
    request.state.user_context = sample_user_context
    
    # Execute
    user_id = get_user_id(request)
    
    # Assert
    assert user_id == "usr_test_456"

def test_get_user_id_anonymous(anonymous_user_context):
    """Test getting user ID for anonymous user."""
    # Setup
    request = Mock()
    request.state.user_context = anonymous_user_context
    
    # Execute
    user_id = get_user_id(request)
    
    # Assert
    assert user_id is None

def test_is_authenticated_true(sample_user_context):
    """Test authentication check for authenticated user."""
    # Setup
    request = Mock()
    request.state.user_context = sample_user_context
    
    # Execute
    authenticated = is_authenticated(request)
    
    # Assert
    assert authenticated is True

def test_is_authenticated_false(anonymous_user_context):
    """Test authentication check for anonymous user."""
    # Setup
    request = Mock()
    request.state.user_context = anonymous_user_context
    
    # Execute
    authenticated = is_authenticated(request)
    
    # Assert
    assert authenticated is False

def test_require_session_success():
    """Test requiring session when session exists."""
    # Setup
    request = Mock()
    request.state.session_id = "session_test_123"
    
    # Execute
    session_id = require_session(request)
    
    # Assert
    assert session_id == "session_test_123"

def test_require_session_failure():
    """Test requiring session when no session exists."""
    # Setup
    request = Mock()
    request.state.session_id = None
    
    # Execute & Assert
    with pytest.raises(ValueError, match="Session required"):
        require_session(request)

# ============================================================================
# FASTAPI DEPENDENCY TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_get_current_user_context_dependency(sample_user_context):
    """Test FastAPI dependency for getting current user context."""
    # Setup
    request = Mock()
    request.state.user_context = sample_user_context
    
    # Execute
    context = await get_current_user_context(request)
    
    # Assert
    assert context == sample_user_context

@pytest.mark.asyncio
async def test_get_current_session_id_dependency():
    """Test FastAPI dependency for getting current session ID."""
    # Setup
    request = Mock()
    request.state.session_id = "session_test_123"
    
    # Execute
    session_id = await get_current_session_id(request)
    
    # Assert
    assert session_id == "session_test_123"

@pytest.mark.asyncio
async def test_get_current_session_id_dependency_failure():
    """Test FastAPI dependency failure when no session."""
    from fastapi import HTTPException
    
    # Setup
    request = Mock()
    request.state.session_id = None
    
    # Execute & Assert
    with pytest.raises(HTTPException) as exc_info:
        await get_current_session_id(request)
    
    assert exc_info.value.status_code == 400
    assert "Session required" in str(exc_info.value.detail)

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_full_middleware_flow(session_middleware, mock_request, mock_response, sample_user_context):
    """Test complete middleware flow from request to response."""
    # Setup
    call_next = AsyncMock(return_value=mock_response)
    mock_request.cookies = {"onderbuik_session": "session_test_123"}
    
    session_data = SessionData(
        session_id="session_test_123",
        user_id="usr_test_456"
    )
    
    session_middleware.profile_manager.get_session.return_value = session_data
    session_middleware.profile_manager.get_user_context.return_value = sample_user_context
    session_middleware.profile_manager.get_profile.return_value = sample_user_context.profile
    
    # Execute
    response = await session_middleware.dispatch(mock_request, call_next)
    
    # Assert
    assert response == mock_response
    assert mock_request.state.session_id == "session_test_123"
    assert mock_request.state.user_context.user_id == "usr_test_456"
    assert mock_request.state.user_context.is_anonymous is False
    
    # Verify all manager methods were called
    session_middleware.profile_manager.get_session.assert_called_once_with("session_test_123")
    session_middleware.profile_manager.get_user_context.assert_called_once_with("session_test_123")
    session_middleware.profile_manager.get_profile.assert_called_once_with("usr_test_456")

@pytest.mark.asyncio
async def test_middleware_with_new_user_flow(session_middleware, mock_request, mock_response, anonymous_user_context):
    """Test middleware flow with new anonymous user."""
    # Setup
    call_next = AsyncMock(return_value=mock_response)
    # No cookies or headers - new user
    
    session_middleware.profile_manager.get_session.return_value = None
    session_middleware.profile_manager.create_session.return_value = "session_new_789"
    session_middleware.profile_manager.get_user_context.return_value = anonymous_user_context
    
    # Execute
    response = await session_middleware.dispatch(mock_request, call_next)
    
    # Assert
    assert response == mock_response
    assert mock_request.state.session_id == "session_new_789"
    assert mock_request.state.user_context.is_anonymous is True
    
    # Verify session creation was called
    session_middleware.profile_manager.create_session.assert_called_once()

# ============================================================================
# EDGE CASES AND ERROR CONDITIONS
# ============================================================================

@pytest.mark.asyncio
async def test_middleware_with_malformed_cookie(session_middleware, mock_request, mock_response):
    """Test middleware handling of malformed session cookie."""
    # Setup
    call_next = AsyncMock(return_value=mock_response)
    mock_request.cookies = {"onderbuik_session": ""}  # Empty cookie
    
    session_middleware.profile_manager.get_session.return_value = None
    session_middleware.profile_manager.create_session.return_value = "session_fallback"
    session_middleware.profile_manager.get_user_context.return_value = UserContext(
        session_id="session_fallback", is_anonymous=True
    )
    
    # Execute
    response = await session_middleware.dispatch(mock_request, call_next)
    
    # Assert
    assert response == mock_response
    assert mock_request.state.session_id == "session_fallback"
    session_middleware.profile_manager.create_session.assert_called_once()

@pytest.mark.asyncio
async def test_middleware_profile_load_failure(session_middleware, mock_request, mock_response):
    """Test middleware handling when profile loading fails."""
    # Setup
    call_next = AsyncMock(return_value=mock_response)
    mock_request.cookies = {"onderbuik_session": "session_test"}
    
    session_data = SessionData(session_id="session_test", user_id="usr_test")
    user_context = UserContext(session_id="session_test", user_id="usr_test", is_anonymous=False)
    
    session_middleware.profile_manager.get_session.return_value = session_data
    session_middleware.profile_manager.get_user_context.return_value = user_context
    session_middleware.profile_manager.get_profile.return_value = None  # Profile load fails
    
    # Execute
    response = await session_middleware.dispatch(mock_request, call_next)
    
    # Assert - should still work, just without profile
    assert response == mock_response
    assert mock_request.state.session_id == "session_test"
    assert mock_request.state.user_context.profile is None
