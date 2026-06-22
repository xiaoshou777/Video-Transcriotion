"""Background task for vocabulary summary generation.

Called from the stop-session route via FastAPI BackgroundTasks. Concatenates
all transcription segments and passes them to the LLM client for vocabulary
extraction.
"""

from __future__ import annotations

import logging

from llm_client import generate_vocabulary_summary
from models import VocabularyCard, VocabularySummary
from session_store import session_store

logger = logging.getLogger(__name__)


async def run_summary_generation(session_id: str) -> None:
    """Generate vocabulary summary for a session (background task).

    Reads all transcription segments from the session, concatenates their
    text, calls the LLM client, and stores the resulting VocabularySummary.

    On success: session.status → DONE, session.summary → extracted cards.
    On failure: session.status → DONE, session.summary → empty cards with
                an error marker word so the frontend can display a message.

    Args:
        session_id: The UUID of the session to summarise.
    """
    state = session_store.get(session_id)
    if state is None:
        logger.error("Session %s not found for summary generation", session_id)
        return

    # Concatenate all segment texts in chronological order
    full_text = " ".join(seg.text for seg in state.segments)

    try:
        summary = await generate_vocabulary_summary(full_text, state.language)
        session_store.update(session_id, status="DONE", summary=summary)
        logger.info(
            "Summary generated for session %s: %d cards",
            session_id,
            len(summary.cards),
        )
    except Exception:
        logger.exception("Summary generation failed for session %s", session_id)
        # Store an empty summary so the frontend can detect the failure
        from datetime import datetime, timezone

        error_card = VocabularyCard(
            word="[生成失败]",
            translation="词汇总结生成失败，请稍后重试",
            example="",
        )
        error_summary = VocabularySummary(
            cards=[error_card],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
        session_store.update(session_id, status="DONE", summary=error_summary)
