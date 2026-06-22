"""Tests for summary_generator.py — mock LLM client, real session store."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from models import (
    SessionState,
    TranscriptionSegment,
    VocabularyCard,
    VocabularySummary,
)
from session_store import session_store
from summary_generator import run_summary_generation


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_session(
    session_id: str,
    language: str = "en",
    segments: list[TranscriptionSegment] | None = None,
) -> None:
    """Create and store a session directly (bypassing the REST API)."""
    now = datetime.now(timezone.utc).isoformat()
    state = SessionState(
        session_id=session_id,
        language=language,  # type: ignore[arg-type]
        status="SUMMARIZING",
        segments=segments or [],
        created_at=now,
    )
    with session_store._lock:
        session_store._sessions[session_id] = state


def _make_segment(id_: str, text: str) -> TranscriptionSegment:
    """Build a minimal transcription segment."""
    return TranscriptionSegment(
        id=id_,
        start_time="00:00:01.000",
        end_time="00:00:02.000",
        text=text,
        language="en",
    )


def _make_mock_summary(cards: list[dict]) -> VocabularySummary:
    """Build a VocabularySummary from card dicts."""
    now = datetime.now(timezone.utc).isoformat()
    return VocabularySummary(
        cards=[VocabularyCard(**c) for c in cards],
        generated_at=now,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clear_store() -> None:
    """Clear the session store before each test."""
    session_store._sessions.clear()


# ---------------------------------------------------------------------------
# Successful generation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generator_updates_session_to_done() -> None:
    """After running the background task with 3 segments, session.status is DONE
    and session.summary is not None."""
    session_id = "test-done-001"
    segments = [
        _make_segment("seg_001", "Hello world."),
        _make_segment("seg_002", "This is a test."),
        _make_segment("seg_003", "Goodbye."),
    ]
    _make_session(session_id, "en", segments)

    mock_summary = _make_mock_summary([
        {"word": "hello", "translation": "你好",
         "example": "Hello world."},
    ])

    with patch(
        "summary_generator.generate_vocabulary_summary",
        AsyncMock(return_value=mock_summary),
    ):
        await run_summary_generation(session_id)

    state = session_store.get(session_id)
    assert state is not None
    assert state.status == "DONE"
    assert state.summary is not None
    assert len(state.summary.cards) == 1


# ---------------------------------------------------------------------------
# Text concatenation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generator_concatenates_all_segments() -> None:
    """The full transcript passed to the LLM client contains all segment texts."""
    session_id = "test-concat-001"
    segments = [
        _make_segment("seg_001", "First sentence."),
        _make_segment("seg_002", "Second sentence."),
        _make_segment("seg_003", "Third sentence."),
    ]
    _make_session(session_id, "en", segments)

    mock_summary = _make_mock_summary([])
    mock_gen = AsyncMock(return_value=mock_summary)

    with patch("summary_generator.generate_vocabulary_summary", mock_gen):
        await run_summary_generation(session_id)

    # Verify the concatenated text was passed to the LLM client
    call_args = mock_gen.call_args
    passed_text: str = call_args[0][0]
    passed_language: str = call_args[0][1]

    assert "First sentence." in passed_text
    assert "Second sentence." in passed_text
    assert "Third sentence." in passed_text
    assert passed_language == "en"


# ---------------------------------------------------------------------------
# LLM failure handling
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generator_handles_llm_failure() -> None:
    """When the LLM client raises an exception, session.status is still DONE
    and summary contains an error-marker card."""
    session_id = "test-fail-001"
    segments = [
        _make_segment("seg_001", "Some text."),
    ]
    _make_session(session_id, "en", segments)

    with patch(
        "summary_generator.generate_vocabulary_summary",
        AsyncMock(side_effect=RuntimeError("API down")),
    ):
        await run_summary_generation(session_id)

    state = session_store.get(session_id)
    assert state is not None
    assert state.status == "DONE"
    assert state.summary is not None
    # Error marker
    assert len(state.summary.cards) == 1
    error_card = state.summary.cards[0]
    assert "[生成失败]" in error_card.word or "失败" in error_card.translation


# ---------------------------------------------------------------------------
# Output structure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generator_output_structure() -> None:
    """The returned summary's cards contain all required fields."""
    session_id = "test-struct-001"
    segments = [
        _make_segment("seg_001", "Test content here."),
    ]
    _make_session(session_id, "ja", segments)

    mock_summary = _make_mock_summary([
        {"word": "勉強", "reading": "べんきょう", "translation": "学习",
         "example": "日本語を勉強しています。"},
    ])

    with patch(
        "summary_generator.generate_vocabulary_summary",
        AsyncMock(return_value=mock_summary),
    ):
        await run_summary_generation(session_id)

    state = session_store.get(session_id)
    assert state is not None
    summary = state.summary
    assert summary is not None
    assert len(summary.cards) == 1

    card = summary.cards[0]
    assert card.word == "勉強"
    assert card.reading == "べんきょう"
    assert card.translation == "学习"
    assert card.example == "日本語を勉強しています。"
    assert summary.generated_at  # ISO timestamp is present
