"""Pydantic data models for the application."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class TranscriptionSegment(BaseModel):
    """A single transcription segment with timestamp and text."""

    id: str
    start_time: str  # format: HH:MM:SS.mmm
    end_time: str  # format: HH:MM:SS.mmm
    text: str
    language: str  # "en" or "ja"


class VocabularyCard(BaseModel):
    """A vocabulary card extracted from transcription."""

    word: str
    translation: str
    example: str
    reading: Optional[str] = None  # only for Japanese


class VocabularySummary(BaseModel):
    """Collection of vocabulary cards with generation timestamp."""

    cards: list[VocabularyCard]
    generated_at: str  # ISO timestamp


StatusType = Literal["IDLE", "RECORDING", "PAUSED", "SUMMARIZING", "DONE"]


class SessionState(BaseModel):
    """Full state of a transcription session."""

    session_id: str
    language: Literal["en", "ja"]
    status: StatusType = "IDLE"
    segments: list[TranscriptionSegment] = []
    summary: Optional[VocabularySummary] = None
    created_at: str  # ISO timestamp
    recording_start_time: Optional[float] = None  # Unix timestamp
    total_recorded_seconds: float = 0.0
    last_resume_time: Optional[float] = None  # Unix timestamp
