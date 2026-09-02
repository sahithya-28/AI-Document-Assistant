"""Thread-safe, in-memory conversation sessions with bounded retention."""

from __future__ import annotations

import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from config import MAX_CONVERSATION_MESSAGES, MEMORY_ENABLED, SESSION_TIMEOUT
from logger import logger


@dataclass(frozen=True)
class ConversationMessage:
    """A strongly typed message retained for one ephemeral chat session."""

    message_id: str
    session_id: str
    role: str
    message: str
    timestamp: datetime

    def to_dict(self) -> Dict[str, str]:
        """Serialize the message for the session history API."""
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        return data


@dataclass
class _ConversationSession:
    messages: List[ConversationMessage]
    last_accessed: datetime


class ConversationMemoryService:
    """Create, retrieve, trim, and clear non-persistent conversation sessions."""

    def __init__(
        self,
        max_messages: int = MAX_CONVERSATION_MESSAGES,
        timeout_seconds: int = SESSION_TIMEOUT,
        enabled: bool = MEMORY_ENABLED,
    ) -> None:
        self.max_messages = max(2, max_messages)
        self.timeout = timedelta(seconds=max(1, timeout_seconds))
        self.enabled = enabled
        self._sessions: Dict[str, _ConversationSession] = {}
        self._lock = threading.RLock()

    def get_or_create_session(self, session_id: Optional[str] = None) -> str:
        """Return an active session ID, creating one when it is absent or expired."""
        with self._lock:
            self._expire_sessions()
            identifier = session_id or str(uuid.uuid4())
            if identifier not in self._sessions:
                self._sessions[identifier] = _ConversationSession([], self._now())
                logger.info("Conversation session created")
            else:
                self._sessions[identifier].last_accessed = self._now()
            return identifier

    def recent_messages(self, session_id: str) -> List[ConversationMessage]:
        """Return a session's bounded history, or an empty history when disabled."""
        if not self.enabled:
            return []
        with self._lock:
            self._expire_sessions()
            session = self._sessions.get(session_id)
            if session is None:
                return []
            session.last_accessed = self._now()
            return list(session.messages)

    def append_exchange(self, session_id: str, question: str, answer: str) -> None:
        """Append user and assistant messages, trimming old entries when needed."""
        if not self.enabled:
            return
        with self._lock:
            session_id = self.get_or_create_session(session_id)
            session = self._sessions[session_id]
            session.messages.extend((
                self._message(session_id, "user", question),
                self._message(session_id, "assistant", answer),
            ))
            if len(session.messages) > self.max_messages:
                del session.messages[:-self.max_messages]
                logger.info("Conversation memory trimmed to %d messages", self.max_messages)
            session.last_accessed = self._now()
            logger.info("Conversation memory contains %d messages", len(session.messages))

    def get_session_history(self, session_id: str) -> Optional[List[ConversationMessage]]:
        """Return history for an active session, or ``None`` if it does not exist."""
        with self._lock:
            self._expire_sessions()
            session = self._sessions.get(session_id)
            if session is None:
                return None
            session.last_accessed = self._now()
            return list(session.messages) if self.enabled else []

    def clear_session(self, session_id: str) -> bool:
        """Delete a session and all of its in-memory messages."""
        with self._lock:
            deleted = self._sessions.pop(session_id, None) is not None
            if deleted:
                logger.info("Conversation session deleted")
            return deleted

    def _expire_sessions(self) -> None:
        cutoff = self._now() - self.timeout
        expired = [identifier for identifier, session in self._sessions.items() if session.last_accessed < cutoff]
        for identifier in expired:
            del self._sessions[identifier]
        if expired:
            logger.info("Expired %d inactive conversation sessions", len(expired))

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _message(self, session_id: str, role: str, message: str) -> ConversationMessage:
        return ConversationMessage(str(uuid.uuid4()), session_id, role, message, self._now())
