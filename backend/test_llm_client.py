"""Tests for llm_client.py — mock-only, no real DeepSeek API calls."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from config import settings
from llm_client import generate_vocabulary_summary
from models import VocabularyCard, VocabularySummary


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_mock_response(cards: list[dict]) -> dict:
    """Build a DeepSeek-style chat completions response."""
    content = json.dumps({"cards": cards})
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": content,
                }
            }
        ]
    }


def _make_mock_httpx_client(response_dict: dict) -> AsyncMock:
    """Create a mock httpx.AsyncClient that returns the given response.

    Uses MagicMock for the response object (so .json() / .raise_for_status()
    are regular synchronous mocks), and AsyncMock only for the client's async
    methods (post, __aenter__).
    """
    mock_response = MagicMock()
    mock_response.json.return_value = response_dict
    mock_response.raise_for_status.return_value = None
    mock_response.status_code = 200

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = mock_response

    return mock_client


# ---------------------------------------------------------------------------
# English vocabulary generation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_client_en() -> None:
    """Mock DeepSeek returning English vocabulary → cards list > 0,
    each card has word/translation/example, no reading."""
    cards = [
        {"word": "ubiquitous", "translation": "无处不在的",
         "example": "Smartphones have become ubiquitous in modern society."},
        {"word": "society", "translation": "社会",
         "example": "Smartphones have become ubiquitous in modern society."},
    ]
    mock_client = _make_mock_httpx_client(_make_mock_response(cards))

    with patch("llm_client.httpx.AsyncClient", return_value=mock_client):
        result = await generate_vocabulary_summary(
            "Smartphones have become ubiquitous in modern society.", "en",
        )

    assert isinstance(result, VocabularySummary)
    assert len(result.cards) == 2
    for card in result.cards:
        assert isinstance(card, VocabularyCard)
        assert card.word
        assert card.translation
        assert card.example
        assert card.reading is None  # English cards should have no reading


# ---------------------------------------------------------------------------
# Japanese vocabulary generation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_client_ja() -> None:
    """Mock DeepSeek returning Japanese vocabulary → each card includes reading
    field and it is non-empty."""
    cards = [
        {"word": "勉強", "reading": "べんきょう", "translation": "学习",
         "example": "毎日日本語を勉強しています。"},
        {"word": "日本語", "reading": "にほんご", "translation": "日语",
         "example": "毎日日本語を勉強しています。"},
    ]
    mock_client = _make_mock_httpx_client(_make_mock_response(cards))

    with patch("llm_client.httpx.AsyncClient", return_value=mock_client):
        result = await generate_vocabulary_summary(
            "毎日日本語を勉強しています。", "ja",
        )

    assert isinstance(result, VocabularySummary)
    assert len(result.cards) == 2
    for card in result.cards:
        assert card.word
        assert card.translation
        assert card.example
        assert card.reading is not None
        assert len(card.reading) > 0


# ---------------------------------------------------------------------------
# Empty transcript
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_client_empty_transcript() -> None:
    """Passing an empty string → ValueError containing the Chinese error message."""
    with pytest.raises(ValueError, match="无转写内容，无法生成词汇总结"):
        await generate_vocabulary_summary("", "en")

    # Also test whitespace-only
    with pytest.raises(ValueError, match="无转写内容，无法生成词汇总结"):
        await generate_vocabulary_summary("   \n  \t  ", "ja")


# ---------------------------------------------------------------------------
# Timeout + retry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_client_timeout_retry() -> None:
    """First call times out, second succeeds → returns correct result."""
    cards = [{"word": "test", "translation": "测试",
              "example": "This is a test."}]

    # First client times out, second succeeds
    good_client = _make_mock_httpx_client(_make_mock_response(cards))

    bad_client = AsyncMock()
    bad_client.__aenter__.return_value = bad_client
    bad_client.post.side_effect = httpx.TimeoutException("timed out")

    # Side effect: first call raises timeout, second returns good client
    with patch(
        "llm_client.httpx.AsyncClient",
        side_effect=[bad_client, good_client],
    ) as mock_ctor:
        result = await generate_vocabulary_summary("This is a test.", "en")

    assert len(result.cards) == 1
    assert result.cards[0].word == "test"
    assert mock_ctor.call_count == 2  # two attempts


# ---------------------------------------------------------------------------
# API error (non-200)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_client_api_error() -> None:
    """Mock a 500 response → RuntimeError with Chinese message."""
    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Server error", request=MagicMock(), response=MagicMock(status_code=500),
    )
    mock_response.status_code = 500

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = mock_response

    with patch("llm_client.httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(RuntimeError, match="词汇总结生成失败，请稍后重试"):
            await generate_vocabulary_summary("Some transcript text.", "en")


# ---------------------------------------------------------------------------
# Config from .env
# ---------------------------------------------------------------------------


def test_llm_client_config_from_env() -> None:
    """Verify that Settings().model_id matches the .env MODEL_ID value."""
    assert settings.model_id == "deepseek-v4-pro"
    assert settings.api_key  # should be present (not empty)
    assert settings.base_url  # should be present (not empty)
