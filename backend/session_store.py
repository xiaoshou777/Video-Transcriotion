"""Thread-safe in-memory session store.

Sessions are stored in a plain dict protected by a threading.Lock.
Single-worker uvicorn means concurrent access is limited, but the lock
provides safety for any async interleaving.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

from models import SessionState


class SessionStore:
    """Thread-safe dict-based storage for transcription sessions."""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}
        self._lock = threading.Lock()

    def create(self, language: str) -> SessionState:
        """Create a new session with the given language.

        Args:
            language: "en" for English or "ja" for Japanese.

        Returns:
            The newly created SessionState.
        """
        session_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        state = SessionState(
            session_id=session_id,
            language=language,  # type: ignore[arg-type]
            status="IDLE",
            created_at=now,
        )
        with self._lock:
            self._sessions[session_id] = state
        return state

    def get(self, session_id: str) -> SessionState | None:
        """Get a session by ID.

        Args:
            session_id: The session UUID.

        Returns:
            The SessionState if found, None otherwise.
        """
        with self._lock:
            return self._sessions.get(session_id)

    def update(self, session_id: str, **kwargs: object) -> None:
        """Update fields of an existing session.

        Args:
            session_id: The session UUID.
            **kwargs: Key-value pairs to set on the SessionState.

        Raises:
            KeyError: If the session_id does not exist.
        """
        with self._lock:
            if session_id not in self._sessions:
                raise KeyError(f"Session not found: {session_id}")
            state = self._sessions[session_id]
            for key, value in kwargs.items():
                if hasattr(state, key):
                    setattr(state, key, value)
            # Re-assign to trigger any future change tracking
            self._sessions[session_id] = state

    def delete(self, session_id: str) -> None:
        """Remove a session.

        Args:
            session_id: The session UUID.
        """
        with self._lock:
            self._sessions.pop(session_id, None)


# Module-level singleton — import this everywhere.
session_store = SessionStore()
