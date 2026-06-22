"""DeepSeek LLM client for vocabulary summary generation.

Provides a single async function that sends the full transcript to the
DeepSeek API and returns a structured VocabularySummary.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import httpx

from config import settings
from models import VocabularyCard, VocabularySummary

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompt templates
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT_EN = """You are a language learning assistant. Your task is to extract \
important vocabulary words from an English transcript and create structured \
vocabulary cards for a learner.

**Important vocabulary** means words that are:
- Semantically significant to understanding the content
- Useful for a language learner to know (not overly basic like "the", "a", "is")
- Appearing with enough context to be meaningful

The number of cards is entirely up to you — include as many or as few as you deem \
valuable. Quality over quantity.

For each word you select:
- **word**: the word or phrase as it appears in the transcript
- **translation**: a concise Chinese translation
- **example**: the COMPLETE sentence where this word FIRST appears in the transcript

Output a JSON object with a single key "cards" containing an array of card objects. \
Each card must have the keys "word", "translation", and "example".

Example output:
{
  "cards": [
    {
      "word": "ubiquitous",
      "translation": "无处不在的",
      "example": "Smartphones have become ubiquitous in modern society."
    }
  ]
}"""

_SYSTEM_PROMPT_JA = """You are a language learning assistant. Your task is to extract \
important vocabulary words from a Japanese transcript and create structured \
vocabulary cards for a learner.

**Important vocabulary** means words that are:
- Semantically significant to understanding the content
- Useful for a language learner to know (not overly basic particles like は、が、を)
- Appearing with enough context to be meaningful

The number of cards is entirely up to you — include as many or as few as you deem \
valuable. Quality over quantity.

For each word you select:
- **word**: the word or phrase as it appears in the transcript (kanji form)
- **reading**: the hiragana reading (furigana) for the word
- **translation**: a concise Chinese translation
- **example**: the COMPLETE sentence where this word FIRST appears in the transcript

Output a JSON object with a single key "cards" containing an array of card objects. \
Each card must have the keys "word", "reading", "translation", and "example".

Example output:
{
  "cards": [
    {
      "word": "勉強",
      "reading": "べんきょう",
      "translation": "学习",
      "example": "毎日日本語を勉強しています。"
    }
  ]
}"""

_SYSTEM_PROMPTS = {"en": _SYSTEM_PROMPT_EN, "ja": _SYSTEM_PROMPT_JA}

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def generate_vocabulary_summary(
    transcript: str,
    language: str,
) -> VocabularySummary:
    """Generate a vocabulary summary from a full transcript using DeepSeek.

    Args:
        transcript: The full concatenated transcription text.
        language: "en" for English or "ja" for Japanese.

    Returns:
        A VocabularySummary containing the extracted vocabulary cards.

    Raises:
        ValueError: If the transcript is empty or whitespace-only.
        RuntimeError: If the LLM call fails after retries, or the response
                      cannot be parsed.
    """
    stripped = transcript.strip()
    if not stripped:
        raise ValueError("无转写内容，无法生成词汇总结")

    system_prompt = _SYSTEM_PROMPTS.get(language, _SYSTEM_PROMPT_EN)
    user_prompt = (
        f"Here is the transcript. Extract important vocabulary and "
        f"return the JSON:\n\n{stripped}"
    )

    # First attempt + one retry on timeout
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            return await _call_deepseek(system_prompt, user_prompt, language)
        except httpx.TimeoutException as exc:
            last_error = exc
            logger.warning(
                "DeepSeek API timeout on attempt %d/2, %s",
                attempt + 1,
                "retrying..." if attempt == 0 else "giving up",
            )
            if attempt == 0:
                continue
        except (httpx.HTTPStatusError, httpx.RequestError) as exc:
            # Don't retry on non-timeout errors
            last_error = exc
            break
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            last_error = exc
            break

    if isinstance(last_error, httpx.TimeoutException):
        raise RuntimeError("词汇总结生成失败，请稍后重试") from last_error
    if isinstance(last_error, (httpx.HTTPStatusError, httpx.RequestError)):
        raise RuntimeError("词汇总结生成失败，请稍后重试") from last_error
    if isinstance(last_error, (json.JSONDecodeError, KeyError, TypeError)):
        raise RuntimeError("词汇总结生成失败，请稍后重试") from last_error
    # Should not reach here, but just in case
    raise RuntimeError("词汇总结生成失败，请稍后重试") from last_error


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _call_deepseek(
    system_prompt: str,
    user_prompt: str,
    language: str,
) -> VocabularySummary:
    """Make a single call to the DeepSeek chat completions API.

    Args:
        system_prompt: The system-level instruction.
        user_prompt: The user message containing the transcript.
        language: The language code (used for validation on the returned cards).

    Returns:
        A parsed VocabularySummary.

    Raises:
        httpx.HTTPStatusError: On non-2xx responses.
        httpx.TimeoutException: On request timeout.
        json.JSONDecodeError: If the response body is not valid JSON.
        KeyError / TypeError: If the JSON structure doesn't match expectations.
    """
    url = f"{settings.base_url}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.3,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()

    data = response.json()
    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)

    # Build vocabulary cards from the parsed JSON
    cards: list[VocabularyCard] = []
    for item in parsed.get("cards", []):
        card = VocabularyCard(
            word=item["word"],
            translation=item["translation"],
            example=item["example"],
            reading=item.get("reading"),
        )
        cards.append(card)

    now = datetime.now(timezone.utc).isoformat()
    return VocabularySummary(cards=cards, generated_at=now)
