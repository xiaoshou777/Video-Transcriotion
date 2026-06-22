"""WebSocket endpoint for real-time audio streaming and transcription.

ws://host/ws/transcribe/{session_id}

Client → Server messages:
  {"type": "audio", "data": "<base64-encoded-audio-chunk>", "sampleRate": 48000}
  {"type": "control", "action": "pause" | "resume"}

Server → Client messages:
  {"type": "transcription", "segment": {...}}
"""

from __future__ import annotations

import asyncio
import base64
import logging
import sys
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from asr_client import DashScopeASRClient
from audio_processor import FFmpegStreamProcessor
from models import TranscriptionSegment
from session_store import session_store

logger = logging.getLogger(__name__)
# Ensure warnings are visible even if basicConfig was a no-op
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

router = APIRouter(tags=["websocket"])

# Per-session segment counter for generating unique IDs
_segment_counters: dict[str, int] = {}


def _format_timestamp(seconds: float) -> str:
    """Convert a float second count to HH:MM:SS.mmm format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def _next_segment_id(session_id: str) -> str:
    """Generate the next sequential segment ID for a session."""
    _segment_counters[session_id] = _segment_counters.get(session_id, 0) + 1
    return f"seg_{_segment_counters[session_id]:03d}"


async def push_transcription(ws: WebSocket, segment: TranscriptionSegment) -> None:
    """Send a transcription segment to the client per design document §3.3."""
    await ws.send_json({
        "type": "transcription",
        "segment": {
            "id": segment.id,
            "startTime": segment.start_time,
            "endTime": segment.end_time,
            "text": segment.text,
            "isFinal": True,
        },
    })


@router.websocket("/ws/transcribe/{session_id}")
async def websocket_transcribe(ws: WebSocket, session_id: str) -> None:
    """WebSocket endpoint for real-time audio transcription.

    1. Validate session exists and is IDLE/RECORDING/PAUSED, else close with 1008.
    2. Transition to RECORDING, init timestamps.
    3. Start persistent ffmpeg stream processor + DashScope ASR + receiver task.
    4. Message loop: audio → ffmpeg resample → DashScope; handle controls.
    5. On disconnect: update recorded time, tear down ffmpeg + ASR.
    """
    await ws.accept()

    # ------------------------------------------------------------------
    # Connection validation
    # ------------------------------------------------------------------
    state = session_store.get(session_id)
    if state is None:
        await ws.send_json({"type": "error", "message": "Session not found"})
        await ws.close(code=1008)
        return

    if state.status not in ("IDLE", "RECORDING", "PAUSED"):
        await ws.send_json({
            "type": "error",
            "message": f"Session is {state.status}, expected IDLE / RECORDING / PAUSED",
        })
        await ws.close(code=1008)
        return

    is_reconnect = state.status in ("RECORDING", "PAUSED")

    # ------------------------------------------------------------------
    # Transition to RECORDING (or resume on reconnect)
    # ------------------------------------------------------------------
    now = time.time()
    update_kwargs: dict = {"status": "RECORDING", "last_resume_time": now}
    if not is_reconnect:
        update_kwargs.update({
            "recording_start_time": now,
            "total_recorded_seconds": 0.0,
        })
    session_store.update(session_id, **update_kwargs)
    language = state.language

    # ------------------------------------------------------------------
    # Set up DashScope ASR + background receiver
    # ------------------------------------------------------------------
    asr_client = DashScopeASRClient(language=language)
    try:
        await asr_client.__aenter__()
        logger.info("DashScope ASR connected successfully (session=%s, lang=%s)", session_id, language)
    except Exception as exc:
        logger.error("Failed to connect to DashScope ASR: %s", exc)
        err_msg = str(exc)
        if "401" in err_msg or "403" in err_msg or "Unauthorized" in err_msg:
            detail = "DASHSCOPE_API_KEY 无效或已过期"
        elif "timeout" in err_msg.lower():
            detail = "连接 DashScope 超时，请检查网络"
        elif "dns" in err_msg.lower() or "getaddrinfo" in err_msg.lower():
            detail = "无法解析 dashscope.aliyuncs.com，请检查 DNS / 网络"
        else:
            detail = f"DashScope 连接失败：{err_msg}"
        await ws.send_json({
            "type": "error",
            "message": f"语音识别服务连接失败 — {detail}",
        })
        await ws.close(code=1011)
        return

    # ------------------------------------------------------------------
    # Persistent ffmpeg stream processor
    # Started lazily on first audio chunk so we know the browser's sample rate.
    # This eliminates the ~50-100ms per-chunk spawn overhead of the old
    # one-shot convert_to_pcm() approach.
    # ------------------------------------------------------------------
    ffmpeg_processor: FFmpegStreamProcessor | None = None
    _ffmpeg_input_rate: int | None = None

    async def _ensure_ffmpeg(input_sample_rate: int) -> bool:
        """Start the persistent ffmpeg processor if not already running."""
        nonlocal ffmpeg_processor, _ffmpeg_input_rate
        if ffmpeg_processor is not None:
            return True
        try:
            ffmpeg_processor = FFmpegStreamProcessor()
            await ffmpeg_processor.start(input_sample_rate=input_sample_rate)
            _ffmpeg_input_rate = input_sample_rate
            logger.info(
                "Persistent ffmpeg started (session=%s, input_rate=%d Hz)",
                session_id, input_sample_rate,
            )
            return True
        except Exception as exc:
            logger.error("Failed to start persistent ffmpeg: %s", exc)
            try:
                await ws.send_json({
                    "type": "error",
                    "message": f"音频处理引擎启动失败 — {exc}",
                })
            except Exception:
                pass
            return False

    # Track audio send success/failure for diagnostics
    _stats = {"audio_sent": 0, "asr_results": 0}

    # Per-sentence dedup: DashScope sends incremental updates for the same
    # sentence (e.g. "If" → "If she" → "If she gets").  We track the last
    # sentence_id and replace the previous segment in-place when the same
    # sentence is updated, instead of appending duplicate near-copies.
    _last_sentence_id: int = -1

    async def _asr_receiver() -> None:
        """Background task: read from DashScope and push to client.

        DashScope sends incremental sentence updates (each ``result-generated``
        carries the latest version of the current sentence text).  We deduplicate
        by ``sentence_id``: when the same sentence is updated, the previous
        segment is replaced in-place rather than appended.  This eliminates the
        "If" / "If she" / "If she gets" duplication from the transcript.
        """
        nonlocal _last_sentence_id

        try:
            async for result in asr_client.receive():
                text = result["text"]
                sentence_id = result.get("sentence_id", 0)

                _stats["asr_results"] += 1
                logger.info(
                    "ASR result #%d for session %s (sent_id=%d): %s",
                    _stats["asr_results"], session_id, sentence_id, text[:80],
                )
                current = session_store.get(session_id)
                if current is None:
                    break
                rec_seconds = current.total_recorded_seconds

                # Determine end timestamp for this update
                end_seconds = rec_seconds + max(1.0, len(text) / 15.0)
                end_ts = _format_timestamp(end_seconds)

                # --- Dedup: same sentence_id → replace last segment ---
                if sentence_id == _last_sentence_id and current.segments:
                    last_seg = current.segments[-1]
                    last_seg.text = text
                    last_seg.end_time = end_ts
                    session_store.update(session_id, total_recorded_seconds=end_seconds)

                    try:
                        await push_transcription(ws, last_seg)
                    except Exception:
                        logger.warning(
                            "Failed to push updated transcription for session %s", session_id,
                        )
                        break
                else:
                    # New sentence → create a fresh segment
                    seg_id = _next_segment_id(session_id)
                    start_ts = (
                        _format_timestamp(rec_seconds)
                        if not current.segments
                        else current.segments[-1].end_time
                    )
                    segment = TranscriptionSegment(
                        id=seg_id,
                        start_time=start_ts,
                        end_time=end_ts,
                        text=text,
                        language=current.language,
                    )
                    current.segments.append(segment)
                    _last_sentence_id = sentence_id
                    session_store.update(session_id, total_recorded_seconds=end_seconds)

                    try:
                        await push_transcription(ws, segment)
                    except Exception:
                        logger.warning(
                            "Failed to push transcription for session %s", session_id,
                        )
                        break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("ASR receiver error for session %s: %s", session_id, exc)

    receiver_task = asyncio.create_task(_asr_receiver())

    # ------------------------------------------------------------------
    # Message loop
    # ------------------------------------------------------------------
    _audio_failures = 0
    _last_audio_error = ""
    try:
        while True:
            data = await ws.receive_json()

            msg_type = data.get("type", "")

            # --- audio message ---
            if msg_type == "audio":
                current_state = session_store.get(session_id)
                if current_state is None or current_state.status != "RECORDING":
                    continue

                # Decode base64
                raw = data.get("data", "")
                try:
                    audio_bytes = base64.b64decode(raw)
                except Exception:
                    logger.warning("Invalid base64 audio data from session %s", session_id)
                    continue

                # Read the browser's AudioContext sample rate
                input_sample_rate = data.get("sampleRate", 48000)

                # Start persistent ffmpeg on first audio chunk
                if ffmpeg_processor is None:
                    if not await _ensure_ffmpeg(input_sample_rate):
                        _audio_failures += 1
                        if _audio_failures >= 5:
                            try:
                                await ws.send_json({
                                    "type": "warning",
                                    "message": "音频处理引擎启动失败，请确认 ffmpeg 已安装并重启后端。",
                                })
                            except Exception:
                                pass
                        continue

                # First-audio diagnostics
                if _stats["audio_sent"] == 0 and _audio_failures == 0 and len(audio_bytes) >= 2:
                    raw_max = 0
                    end = min(len(audio_bytes) - 1, 2000)
                    for i in range(0, end, 2):
                        sample = int.from_bytes(audio_bytes[i:i + 2], "little", signed=True)
                        if abs(sample) > raw_max:
                            raw_max = abs(sample)
                    logger.info(
                        "First raw audio from browser: len=%d, max_sample=%d, sampleRate=%d",
                        len(audio_bytes), raw_max, input_sample_rate,
                    )

                # Process audio through persistent ffmpeg → send to ASR
                try:
                    pcm_bytes = await ffmpeg_processor.process(audio_bytes)
                    await asr_client.send_audio(pcm_bytes)
                    _audio_failures = 0
                    _last_audio_error = ""
                    _stats["audio_sent"] += 1

                    if _stats["audio_sent"] <= 1 or _stats["audio_sent"] % 50 == 0:
                        pcm_len = len(pcm_bytes)
                        max_sample = 0
                        if pcm_len >= 2:
                            end = min(pcm_len - 1, 2000)
                            for i in range(0, end, 2):
                                sample = int.from_bytes(pcm_bytes[i:i + 2], "little", signed=True)
                                if abs(sample) > max_sample:
                                    max_sample = abs(sample)
                        logger.info(
                            "Audio sent to ASR (session=%s, count=%d, sampleRate=%d, "
                            "pcm_len=%d, max_sample=%d)",
                            session_id, _stats["audio_sent"], input_sample_rate,
                            pcm_len, max_sample,
                        )
                except Exception as exc:
                    _audio_failures += 1
                    _last_audio_error = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                    logger.warning(
                        "Audio processing failed for session %s (attempt %d, sampleRate=%d): %s",
                        session_id, _audio_failures, input_sample_rate, _last_audio_error,
                    )
                    if _audio_failures == 5:
                        try:
                            await ws.send_json({
                                "type": "warning",
                                "message": (
                                    f"音频处理连续失败（{_last_audio_error}）。"
                                    f"采样率={input_sample_rate}Hz，"
                                    f"请确认 ffmpeg 已安装并重启后端。"
                                ),
                            })
                        except Exception:
                            pass

            # --- control: pause / resume ---
            elif msg_type == "control":
                action = data.get("action", "")
                current_state = session_store.get(session_id)

                if action == "pause":
                    if current_state is not None and current_state.status == "RECORDING":
                        elapsed = time.time() - (current_state.last_resume_time or time.time())
                        new_total = current_state.total_recorded_seconds + elapsed
                        session_store.update(
                            session_id,
                            status="PAUSED",
                            total_recorded_seconds=new_total,
                        )
                        logger.debug("Session %s paused at %.2fs", session_id, new_total)

                elif action == "resume":
                    if current_state is not None and current_state.status == "PAUSED":
                        session_store.update(
                            session_id,
                            status="RECORDING",
                            last_resume_time=time.time(),
                        )
                        logger.debug("Session %s resumed", session_id)

                else:
                    logger.warning("Unknown control action '%s' from session %s", action, session_id)

            elif msg_type == "ping":
                pass  # heartbeat — ignore silently
            else:
                logger.warning("Unknown message type '%s' from session %s", msg_type, session_id)

    except WebSocketDisconnect:
        # ------------------------------------------------------------------
        # Disconnect: update total_recorded_seconds, do NOT auto-stop
        # ------------------------------------------------------------------
        final_state = session_store.get(session_id)
        if final_state is not None and final_state.status == "RECORDING":
            elapsed = time.time() - (final_state.last_resume_time or time.time())
            session_store.update(session_id, total_recorded_seconds=final_state.total_recorded_seconds + elapsed)
        logger.info(
            "WebSocket disconnected (session=%s, audio_sent=%d, asr_results=%d, failures=%d)",
            session_id, _stats["audio_sent"], _stats["asr_results"], _audio_failures,
        )

    finally:
        # ------------------------------------------------------------------
        # Cleanup: cancel receiver, close ASR, stop persistent ffmpeg
        # ------------------------------------------------------------------
        receiver_task.cancel()
        try:
            await receiver_task
        except asyncio.CancelledError:
            pass
        await asr_client.__aexit__(None, None, None)

        if ffmpeg_processor is not None:
            await ffmpeg_processor.stop()
