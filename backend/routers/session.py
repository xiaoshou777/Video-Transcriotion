"""REST API routes for session management.

POST   /api/session              — create a new transcription session
POST   /api/session/{id}/stop    — stop recording, trigger summarization
GET    /api/session/{id}/summary — poll vocabulary summary status
GET    /api/session/{id}/export  — download full transcript as TXT
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import PlainTextResponse

from models import SessionState
from session_store import session_store
from summary_generator import run_summary_generation

router = APIRouter(tags=["session"])

# ---------------------------------------------------------------------------
# POST /api/session
# ---------------------------------------------------------------------------


@router.post("/session", status_code=201, response_model=SessionState)
async def create_session(body: dict[str, str]) -> SessionState:
    """Create a new transcription session.

    Request body: {"language": "en"} or {"language": "ja"}
    """
    language = body.get("language", "")
    if language not in ("en", "ja"):
        raise HTTPException(
            status_code=422,
            detail="language must be 'en' or 'ja'",
        )
    return session_store.create(language)


# ---------------------------------------------------------------------------
# POST /api/session/{session_id}/stop
# ---------------------------------------------------------------------------


@router.post("/session/{session_id}/stop")
async def stop_session(session_id: str, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Stop the transcription session and trigger vocabulary summary generation.

    The summary generation runs as a background task via the LLM client.
    """
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    session_store.update(session_id, status="SUMMARIZING")

    background_tasks.add_task(run_summary_generation, session_id)

    return {"status": "SUMMARIZING"}


# ---------------------------------------------------------------------------
# GET /api/session/{session_id}/summary
# ---------------------------------------------------------------------------


@router.get("/session/{session_id}/summary")
async def get_summary(session_id: str) -> dict:
    """Poll the vocabulary summary status.

    Returns:
        {"status": "generating"} — still in progress
        {"status": "done", "summary": {...}} — summary ready
    """
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if state.summary is None:
        return {"status": "generating"}

    return {"status": "done", "summary": state.summary.model_dump()}


# ---------------------------------------------------------------------------
# GET /api/session/{session_id}/export
# ---------------------------------------------------------------------------


@router.get("/session/{session_id}/export", response_class=PlainTextResponse)
async def export_transcript(session_id: str) -> PlainTextResponse:
    """Export the full transcript as a plain-text file.

    Returns a TXT file with headers, timed segments, and vocabulary summary.
    Only available when status is DONE.
    """
    state = session_store.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if state.status != "DONE":
        raise HTTPException(
            status_code=400,
            detail="Transcript is not ready yet. Please wait for summarization to complete.",
        )

    # Build the TXT content — clean prose format (no per-line timestamps)
    lines: list[str] = []
    lines.append("小鱼视频转写 — 转录文本")
    lines.append("========================")
    lang_label = "英语" if state.language == "en" else "日语"
    lines.append(f"语言：{lang_label}")
    lines.append(f"导出时间：{state.created_at}")

    # Recording duration as metadata (not per-line timestamps)
    if state.segments:
        first_ts = state.segments[0].start_time
        last_ts = state.segments[-1].end_time
        lines.append(f"录制时段：{first_ts} — {last_ts}")
    lines.append("")

    # Full transcript as continuous flowing text
    full_text = " ".join(seg.text for seg in state.segments)
    lines.append(full_text)

    if state.summary and state.summary.cards:
        lines.append("")
        lines.append("--- 重要词汇总结 ---")
        for card in state.summary.cards:
            parts = [card.word, "|", card.translation]
            if card.reading:
                parts.insert(1, f"（{card.reading}）")
            lines.append(" ".join(parts))
            lines.append(f"  例句：{card.example}")
            lines.append("")

    content = "\n".join(lines)
    short_id = session_id[:8]
    headers = {
        "Content-Disposition": f'attachment; filename="transcript_{short_id}.txt"',
    }
    return PlainTextResponse(content, media_type="text/plain; charset=utf-8", headers=headers)
