# core/contracts/session.py

"""
Session management contracts - stateful user interactions.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class SessionState(Enum):
    """Session lifecycle states."""
    ACTIVE = "active"
    IDLE = "idle"
    EXPIRED = "expired"
    TERMINATED = "terminated"

@dataclass
class SessionContext:
    """User session context."""
    session_id: str
    user_id: Optional[str]  # May be anonymous
    state: SessionState

    # Language preference
    detected_language: str = "en"
    preferred_language: str = "en"

    # Conversation history
    message_count: int = 0
    query_history: list[str] = field(default_factory=list)

    # Cost tracking
    total_cost_usd: float = 0.0
    remaining_budget_usd: float = 10.0  # Daily limit

    # Timing
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    ttl_seconds: int = 1800  # 30 minutes

    @property
    def is_expired(self) -> bool:
        """Check if session has expired."""
        elapsed = (datetime.now() - self.last_activity).seconds
        return elapsed > self.ttl_seconds

    @property
    def can_process(self) -> bool:
        """Check if session can process more requests."""
        return (
            self.state == SessionState.ACTIVE and
            self.remaining_budget_usd > 0 and
            not self.is_expired
        )

class SessionManager(ABC):
    """Abstract session management contract."""

    @abstractmethod
    async def create_session(
        self,
        user_id: Optional[str] = None,
        detected_language: str = "en"  # noqa: ARG002
    ) -> SessionContext:
        """
        Create new session.

        MUST generate secure session ID.
        MUST initialize with appropriate defaults.
        MUST store in fast cache (ChromaDB).
        """
        pass

    @abstractmethod
    async def get_session(
        self,
        session_id: str
    ) -> Optional[SessionContext]:
        """
        Retrieve session by ID.

        MUST check expiration.
        MUST update last_activity on access.
        MUST handle missing sessions gracefully.
        """
        pass

    @abstractmethod
    async def update_session(
        self,
        session_id: str,
        updates: dict[str, Any]
    ) -> SessionContext:
        """
        Update session state.

        MUST be atomic.
        MUST validate budget constraints.
        MUST track costs accurately.
        """
        pass

    @abstractmethod
    async def terminate_session(
        self,
        session_id: str,
        reason: str = "user_logout"
    ) -> None:
        """
        Terminate session explicitly.

        MUST clean up resources.
        MUST preserve audit log.
        """
        pass
