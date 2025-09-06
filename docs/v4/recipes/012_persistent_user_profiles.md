# Recipe 012: Persistent User Profiles

**Objective**: Implement persistent user profiles that maintain preferences, history, and personalization data across sessions (simplified for local development without authentication).

## Context

We already have the UsersCollection (Recipe 007) with the data model. Now we need to implement the profile management layer that:

- Creates and manages user profiles
- Tracks user behavior and preferences
- Provides personalization data to other components
- Simple user identification for local development

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   API Layer                          │
│                /user/profile                         │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│              ProfileManager                          │
│         (High-level orchestration)                   │
│  - Profile lifecycle (create/update/delete)          │
│  - Session-based user identification                 │
│  - Preference management                             │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│            UsersCollection                           │
│         (Already implemented)                        │
│  - CRUD operations                                   │
│  - Preference storage                                │
│  - Search history                                    │
└──────────────────────────────────────────────────────┘
```

## Implementation Steps

### Step 1: Profile Manager Service

Create `de_onderbuik_v4/core/profile/profile_manager.py`:

```python
"""
User Profile Manager - Persistent User Profile Orchestration

Purpose:
    Manages user profiles with preferences and history tracking.
    Provides high-level interface for profile operations with simple session-based identification.

Critical Components:
    - ProfileManager: Main orchestrator for user profiles
    - SessionManager: Simple session-based user tracking
    - ProfileMigrator: Handles profile schema migrations
    - PreferenceManager: User preference management

Navigation Guide:
    1. Start with ProfileManager.__init__ for initialization
    2. See create_or_get_profile() for user profile access
    3. Check update_preferences() for preference learning
    4. Review get_personalization_context() for AI integration

Design Decisions:
    - Session-based user identification for local development
    - In-memory session storage (can be persisted later)
    - Simple preference storage without encryption
    - Trade-off: Simplicity over security for local dev

Dependencies:
    - Used by: API endpoints, MainAgent, SearchEngine
    - Depends on: UsersCollection, ChromaDBManager
    - External: None (simplified for local dev)

Example Usage:
    manager = ProfileManager()
    session_id = "user-session-123"  # From cookie or header
    profile = await manager.create_or_get_profile(session_id, email="user@example.com")
    context = await manager.get_personalization_context(session_id)
"""
```

**Key Methods**:

1. `create_or_get_profile(session_id, email, name, language)` - Get or create user profile
2. `get_profile_by_session(session_id)` - Get profile by session
3. `get_profile(user_id)` - Retrieve full profile
4. `update_preferences(session_id, preferences)` - Update preferences
5. `track_interaction(session_id, interaction_type, data)` - Behavior tracking
6. `get_personalization_context(session_id)` - AI-ready context
7. `export_user_data(user_id)` - Export user data
8. `delete_profile(user_id, hard_delete=False)` - Delete profile

### Step 2: Session Middleware

Create `de_onderbuik_v4/api/middleware/session.py`:

```python
"""
Session Middleware - Simple Session-based User Tracking

Purpose:
    Creates and manages user sessions for local development.
    Injects session context into requests without authentication.

Critical Components:
    - SessionMiddleware: Main middleware class
    - SessionStore: In-memory session storage
    - UserContext: Request-scoped user data

Navigation Guide:
    1. Start with __call__ for request flow
    2. See get_or_create_session() for session management
    3. Check inject_user_context() for context injection

Design Decisions:
    - Cookie-based session IDs for simplicity
    - In-memory storage (can persist to ChromaDB later)
    - No authentication required
    - Auto-create sessions for new users

Dependencies:
    - Used by: All API endpoints
    - Depends on: ProfileManager
    - External: None

Example Usage:
    app.add_middleware(SessionMiddleware, profile_manager=manager)
"""
```

**Key Features**:

1. Automatic session creation for new users
2. Cookie-based session tracking
3. User context injection into requests
4. No authentication overhead
5. Simple session expiry (optional)

### Step 3: Profile API Endpoints

Create `de_onderbuik_v4/api/routes/profile.py`:

```python
"""
Profile API Routes - User Profile Management Endpoints

Purpose:
    REST API endpoints for user profile operations including
    profile creation, preferences, and data export.

Critical Components:
    - Profile creation/retrieval endpoints
    - Preference management endpoints
    - Session-based user identification
    - Data export endpoints

Navigation Guide:
    1. GET /profile - Get or create user profile
    2. PUT /profile - Update profile info
    3. PUT /profile/preferences - Update preferences
    4. GET /profile/export - Export user data
    5. DELETE /profile - Delete profile

Design Decisions:
    - Auto-create profiles on first access
    - Session-based identification
    - Granular preference updates
    - Simple JSON export

Dependencies:
    - Used by: Frontend, CLI tools
    - Depends on: ProfileManager, SessionMiddleware
    - External: None
"""
```

**Endpoints**:

1. `GET /api/v1/profile` - Get or create profile
2. `PUT /api/v1/profile` - Update profile
3. `PUT /api/v1/profile/preferences` - Update preferences
4. `GET /api/v1/profile/history` - Get interaction history
5. `POST /api/v1/profile/track` - Track interaction
6. `DELETE /api/v1/profile` - Delete profile
7. `GET /api/v1/profile/export` - Export data
8. `POST /api/v1/profile/switch` - Switch user (create new session)

### Step 4: Session Management

Create `de_onderbuik_v4/core/profile/session_manager.py`:

```python
"""
Session Manager - Simple Session Management for Local Development

Purpose:
    Manages user sessions with automatic profile creation
    and persistent session storage in ChromaDB.

Critical Components:
    - SessionManager: Core session management
    - SessionStore: ChromaDB-backed session storage
    - ProfileLinker: Links sessions to profiles

Design Decisions:
    - Auto-create profiles for new sessions
    - ChromaDB for session persistence
    - Simple UUID-based session IDs
    - No expiry for local development
"""
```

**Key Methods**:

1. `create_session(user_email=None)` - Create new session
2. `get_session(session_id)` - Get session data
3. `link_profile(session_id, user_id)` - Link to profile
4. `get_active_sessions()` - List active sessions
5. `clear_session(session_id)` - Clear specific session

### Step 5: Preference Learning Integration

Create `de_onderbuik_v4/core/profile/preference_tracker.py`:

```python
"""
Preference Tracker - Implicit Preference Learning

Purpose:
    Tracks user interactions to learn preferences implicitly
    without requiring explicit configuration.

Critical Components:
    - InteractionTracker: Records all user actions
    - PreferenceInferencer: Derives preferences from behavior
    - WeightCalculator: Computes preference strengths

Design Decisions:
    - Event-sourced interaction history
    - Decay function for old interactions
    - Privacy-preserving aggregation
    - Trade-off: Storage vs. personalization quality
"""
```

**Tracked Interactions**:

1. Search queries and refinements
2. Event clicks and dwell time
3. Language switches
4. Time-of-day patterns
5. Location preferences
6. Price range selections
7. Category preferences

## Data Models

### UserProfile (Simplified)

```python
@dataclass
class UserProfile:
    # Core identification
    user_id: str
    session_id: str
    email: Optional[str]  # Optional for anonymous users
    name: Optional[str]
    language_preference: str = "en"
    created_at: datetime

    # Session management
    last_seen: datetime
    session_created: datetime

    # Preferences
    notification_settings: Dict[str, bool] = field(default_factory=dict)
    ui_preferences: Dict[str, Any] = field(default_factory=dict)
    search_preferences: Dict[str, Any] = field(default_factory=dict)

    # Behavioral tracking
    interaction_count: int = 0
    last_interaction: Optional[datetime] = None
    preference_scores: Dict[str, float] = field(default_factory=dict)

    # History
    recent_searches: List[str] = field(default_factory=list)
    viewed_events: List[str] = field(default_factory=list)
    saved_events: List[str] = field(default_factory=list)
```

### Session Model

```python
@dataclass
class SessionData:
    session_id: str
    user_id: Optional[str]  # None for new sessions
    created_at: datetime
    last_activity: datetime
    ip_address: Optional[str]
    user_agent: Optional[str]
    data: Dict[str, Any]  # Temporary session data
```

## Privacy & Data Management

### Local Development Approach

1. **No Authentication**: Simple session-based identification
2. **Data Storage**: All data in ChromaDB collections
3. **Privacy**: Basic data isolation per session/user
4. **Export**: Simple JSON export of all user data

### Data Retention (Simplified)

```python
DATA_RETENTION = {
    'session_lifetime': None,  # No expiry for local dev
    'history_limit': 100,  # Keep last 100 interactions
    'search_history': 50,  # Keep last 50 searches
}
```

### Future Considerations

- Add authentication when moving to production
- Implement proper encryption for sensitive data
- Add GDPR compliance features
- Implement rate limiting for API endpoints

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_profile_manager.py
- test_create_or_get_profile
- test_get_profile_by_session
- test_update_preferences
- test_track_interaction
- test_get_personalization_context
- test_export_user_data
- test_delete_profile

# tests/unit/test_session_middleware.py
- test_session_creation
- test_session_retrieval
- test_session_cookie_handling
- test_user_context_injection

# tests/unit/test_session_manager.py
- test_create_session
- test_link_profile_to_session
- test_get_active_sessions
- test_clear_session

# tests/unit/test_preference_tracker.py
- test_interaction_tracking
- test_preference_inference
- test_preference_scoring
- test_history_management
```

### Integration Tests

```python
# tests/integration/test_profile_flow.py
- test_new_user_profile_creation
- test_session_to_profile_flow
- test_preference_update_flow
- test_interaction_tracking_flow
- test_data_export_flow
- test_profile_deletion_flow
```

## Performance Targets

- Profile creation: < 100ms
- Session creation: < 50ms
- Preference update: < 50ms
- Context retrieval: < 30ms (cached)
- Data export: < 2s for typical user

## Configuration

```python
# config/profile.py
PROFILE_CONFIG = {
    'session_cookie_name': 'onderbuik_session',
    'session_expire': None,  # No expiry for local dev
    'auto_create_profile': True,
    'default_language': 'en',
    'max_interaction_history': 100,
    'max_search_history': 50,
    'max_saved_events': 100,
    'preference_decay_days': 90,
    'enable_anonymous_users': True
}
```

## Session to Profile Linking

```python
async def link_session_to_profile(session_id: str, email: str, name: str = None):
    """
    Link an anonymous session to a user profile.

    Steps:
    1. Get or create profile with email
    2. Copy session data to profile
    3. Link session to user_id
    4. Preserve interaction history
    5. Return updated profile
    """
```

## Error Handling

```python
class ProfileErrors:
    SESSION_NOT_FOUND = "Session not found"
    PROFILE_NOT_FOUND = "User profile not found"
    INVALID_SESSION = "Invalid session ID"
    PROFILE_CREATE_FAILED = "Failed to create profile"
    PREFERENCE_UPDATE_FAILED = "Failed to update preferences"
    EXPORT_FAILED = "Data export failed"
```

## Monitoring

Key metrics to track:

- Session creation rate
- Profile creation rate
- Preference update frequency
- Interaction tracking volume
- Average session duration
- Active sessions count
- Data export requests

## Dependencies

```toml
[tool.poetry.dependencies]
# No additional dependencies needed
# Using existing ChromaDB and FastAPI
```

## Success Criteria

- [ ] Session management working
- [ ] Profile CRUD operations functional
- [ ] Preference tracking active
- [ ] Session-to-profile linking working
- [ ] Data export functional
- [ ] All tests passing
- [ ] Performance targets met

## Notes

- Simplified for local development without authentication
- Session-based user identification via cookies
- All data stored in ChromaDB collections
- Authentication can be added later for production
- Focus on core profile and preference functionality
