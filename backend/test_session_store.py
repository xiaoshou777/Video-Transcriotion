"""Tests for session_store.py."""

from __future__ import annotations

import uuid

import pytest

from models import SessionState
from session_store import SessionStore


class TestSessionStore:
    """Tests for the SessionStore class."""

    def setup_method(self) -> None:
        """Create a fresh store for each test."""
        self.store = SessionStore()

    def test_create_english_session(self) -> None:
        """create("en") returns SessionState with language="en", status="IDLE", valid UUID."""
        state = self.store.create("en")
        assert isinstance(state, SessionState)
        assert state.language == "en"
        assert state.status == "IDLE"
        # Validate UUID format
        uuid.UUID(state.session_id)
        assert state.created_at is not None

    def test_create_japanese_session(self) -> None:
        """create("ja") returns SessionState with language="ja"."""
        state = self.store.create("ja")
        assert state.language == "ja"
        assert state.status == "IDLE"

    def test_get_existing_session(self) -> None:
        """get() returns the correct SessionState for an existing ID."""
        created = self.store.create("en")
        retrieved = self.store.get(created.session_id)
        assert retrieved is not None
        assert retrieved.session_id == created.session_id
        assert retrieved.language == "en"

    def test_get_nonexistent_session(self) -> None:
        """get() returns None for a non-existent ID."""
        result = self.store.get("nonexistent-id")
        assert result is None

    def test_update_existing_session(self) -> None:
        """update() correctly modifies fields on an existing session."""
        state = self.store.create("en")
        self.store.update(state.session_id, status="RECORDING", total_recorded_seconds=10.5)
        updated = self.store.get(state.session_id)
        assert updated is not None
        assert updated.status == "RECORDING"
        assert updated.total_recorded_seconds == 10.5
        # Unchanged fields remain
        assert updated.language == "en"

    def test_update_nonexistent_session(self) -> None:
        """update() raises KeyError for a non-existent ID."""
        with pytest.raises(KeyError, match="Session not found"):
            self.store.update("ghost", status="RECORDING")

    def test_delete_removes_session(self) -> None:
        """delete() removes the session so get() returns None."""
        state = self.store.create("en")
        session_id = state.session_id
        self.store.delete(session_id)
        assert self.store.get(session_id) is None

    def test_delete_nonexistent_does_not_raise(self) -> None:
        """delete() on a non-existent ID does not raise."""
        self.store.delete("ghost")  # should not raise

    def test_create_generates_unique_ids(self) -> None:
        """Create two sessions and verify they have different IDs."""
        s1 = self.store.create("en")
        s2 = self.store.create("ja")
        assert s1.session_id != s2.session_id
