"""Integration tests: WebSocket endpoint + audio processor + DashScope ASR.

End-to-end mock tests that wire the full pipeline:
  Client WebSocket → ffmpeg → DashScope ASR → transcription push → Client

All external dependencies (ffmpeg, DashScope) are mocked.
Verification is done via session state (segments added) to avoid
blocking WebSocket receive issues in the synchronous TestClient.
"""

from __future__ import annotations

import base64
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from main import app
from session_store import session_store


@pytest.fixture
def client() -> TestClient:
    """Return a FastAPI TestClient."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_store() -> None:
    """Clear the session store and segment counters before each test."""
    session_store._sessions.clear()
    from routers import websocket as ws_mod

    ws_mod._segment_counters.clear()


def _create_session(language: str = "en") -> str:
    """Helper: create a session via the REST API and return its ID."""
    resp = TestClient(app).post("/api/session", json={"language": language})
    assert resp.status_code == 201
    return resp.json()["session_id"]


# ---------------------------------------------------------------------------
# Fixtures with configurable ASR output
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_ffmpeg_processor() -> AsyncMock:
    """Mock FFmpegStreamProcessor to return dummy PCM bytes.

    Returns the mock *instance* so tests can assert on ``process()`` calls.
    """
    mock_instance = AsyncMock()
    mock_instance.start = AsyncMock()
    mock_instance.process = AsyncMock(return_value=b"\x00\x01" * 1000)  # 2000 bytes fake PCM
    mock_instance.stop = AsyncMock()
    mock_instance.is_alive = True

    mock_cls = MagicMock(return_value=mock_instance)
    with patch("routers.websocket.FFmpegStreamProcessor", mock_cls):
        yield mock_instance


def _make_asr_mock(transcriptions: list[str]) -> AsyncMock:
    """Build a mock DashScopeASRClient that yields the given texts via receive().

    ``receive()`` now yields dicts with ``text``, ``sentence_id``, ``sentence_end``.
    """
    mock_instance = AsyncMock()
    mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
    mock_instance.__aexit__ = AsyncMock(return_value=None)
    mock_instance.send_audio = AsyncMock()

    async def _receive_gen():
        for i, text in enumerate(transcriptions):
            yield {"text": text, "sentence_id": i + 1, "sentence_end": True}

    mock_instance.receive = _receive_gen
    return mock_instance


def _make_asr_mock_with_duplicates(updates: list[tuple[int, str]]) -> AsyncMock:
    """Build a mock DashScopeASRClient for testing dedup.

    Each tuple is ``(sentence_id, text)``.  When the same ``sentence_id``
    appears multiple times it simulates DashScope's incremental updates
    (e.g. "If" → "If she" → "If she gets").

    ``receive()`` yields dicts with ``text``, ``sentence_id``, ``sentence_end``.
    """
    mock_instance = AsyncMock()
    mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
    mock_instance.__aexit__ = AsyncMock(return_value=None)
    mock_instance.send_audio = AsyncMock()

    async def _receive_gen():
        for sid, text in updates:
            yield {"text": text, "sentence_id": sid, "sentence_end": True}

    mock_instance.receive = _receive_gen
    return mock_instance


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestFullAudioFlow:
    def test_full_audio_flow_segments_stored(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Send 3 audio messages → 3 transcription segments appear in session."""
        mock_asr = _make_asr_mock([
            "Hello world.",
            "This is a test.",
            "Goodbye.",
        ])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                for i in range(3):
                    audio_b64 = base64.b64encode(f"chunk{i}".encode()).decode("utf-8")
                    ws.send_json({"type": "audio", "data": audio_b64})
                    time.sleep(0.15)  # let the ASR receiver task process

        # After disconnect, verify session has 3 segments
        state = session_store.get(session_id)
        assert len(state.segments) == 3
        assert state.segments[0].text == "Hello world."
        assert state.segments[1].text == "This is a test."
        assert state.segments[2].text == "Goodbye."

    def test_segments_have_timestamps(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Each segment has properly formatted start_time and end_time."""
        mock_asr = _make_asr_mock(["One.", "Two."])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                for i in range(2):
                    ws.send_json({
                        "type": "audio",
                        "data": base64.b64encode(f"c{i}".encode()).decode("utf-8"),
                    })
                    time.sleep(0.1)

        import re

        pattern = r"^\d{2}:\d{2}:\d{2}\.\d{3}$"
        for seg in session_store.get(session_id).segments:
            assert re.match(pattern, seg.start_time), f"Bad start_time: {seg.start_time}"
            assert re.match(pattern, seg.end_time), f"Bad end_time: {seg.end_time}"

    def test_segments_have_unique_ids(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Each segment gets a unique sequential ID."""
        mock_asr = _make_asr_mock(["A", "B", "C"])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                for i in range(3):
                    ws.send_json({
                        "type": "audio",
                        "data": base64.b64encode(f"c{i}".encode()).decode("utf-8"),
                    })
                    time.sleep(0.1)

        ids = [s.id for s in session_store.get(session_id).segments]
        assert ids == ["seg_001", "seg_002", "seg_003"]


class TestPauseResumeFlow:
    def test_pause_stops_audio_processing(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Audio sent during pause is NOT forwarded to ffmpeg or ASR."""
        mock_asr = _make_asr_mock(["Before pause."])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                # One audio before pause
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"before").decode("utf-8"),
                })
                time.sleep(0.1)

                # Pause
                ws.send_json({"type": "control", "action": "pause"})
                time.sleep(0.1)

                mock_ffmpeg_processor.process.reset_mock()
                mock_asr.send_audio.reset_mock()

                # Audio during pause — should be ignored
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"during-pause").decode("utf-8"),
                })
                time.sleep(0.1)

                # ffmpeg NOT called for paused audio
                mock_ffmpeg_processor.process.assert_not_called()
                mock_asr.send_audio.assert_not_called()

    def test_resume_continues_audio_processing(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """After resume, audio flows through the pipeline again."""
        mock_asr = _make_asr_mock(["Before pause.", "After resume."])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                # Send → pause → resume
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"pre").decode("utf-8"),
                })
                time.sleep(0.1)

                ws.send_json({"type": "control", "action": "pause"})
                time.sleep(0.05)

                ws.send_json({"type": "control", "action": "resume"})
                time.sleep(0.05)

                # Reset and send audio post-resume
                mock_ffmpeg_processor.process.reset_mock()
                mock_asr.send_audio.reset_mock()

                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"post").decode("utf-8"),
                })
                time.sleep(0.15)

                # Both ffmpeg and ASR should have been called for post-resume audio
                mock_ffmpeg_processor.process.assert_called_once()
                mock_asr.send_audio.assert_called_once()

    def test_segments_count_respects_pause(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Only non-paused audio produces transcription segments."""
        mock_asr = _make_asr_mock(["First.", "Third."])  # 2 results for 2 active chunks

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                # Send audio (active)
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"first").decode("utf-8"),
                })
                time.sleep(0.1)

                # Pause → send audio (should be ignored) → resume
                ws.send_json({"type": "control", "action": "pause"})
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"second-ignored").decode("utf-8"),
                })
                time.sleep(0.05)

                ws.send_json({"type": "control", "action": "resume"})
                time.sleep(0.05)

                # Send audio (active again)
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(b"third").decode("utf-8"),
                })
                time.sleep(0.15)

        # Only 2 segments (the paused audio was ignored)
        state = session_store.get(session_id)
        assert len(state.segments) == 2


class TestAudioProcessingPipeline:
    def test_ffmpeg_output_feeds_dashscope(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """The PCM bytes from ffmpeg are sent to DashScope, not the raw input."""
        mock_asr = _make_asr_mock(["Pipeline test."])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                raw_audio = b"original-audio-bytes"
                ws.send_json({
                    "type": "audio",
                    "data": base64.b64encode(raw_audio).decode("utf-8"),
                })
                time.sleep(0.2)

        # ffmpeg received the original audio
        mock_ffmpeg_processor.process.assert_called_with(raw_audio)

        # DashScope received the ffmpeg output, not the original
        pcm_to_asr = mock_asr.send_audio.call_args[0][0]
        assert pcm_to_asr == mock_ffmpeg_processor.process.return_value
        assert pcm_to_asr != raw_audio

    def test_multiple_audio_chunks_pipeline(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """N audio chunks → N ffmpeg calls → N DashScope sends."""
        mock_asr = _make_asr_mock(["A", "B", "C"])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                for i in range(3):
                    ws.send_json({
                        "type": "audio",
                        "data": base64.b64encode(f"audio-{i}".encode()).decode("utf-8"),
                    })
                    time.sleep(0.1)

        assert mock_ffmpeg_processor.process.call_count == 3
        assert mock_asr.send_audio.call_count == 3

    def test_language_propagates_to_asr(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Japanese session creates DashScopeASRClient with language='ja'."""
        mock_asr = _make_asr_mock([])

        session_id = _create_session("ja")

        with patch(
            "routers.websocket.DashScopeASRClient", return_value=mock_asr
        ) as mock_asr_cls:
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                pass

        # Verify DashScopeASRClient was constructed with language="ja"
        mock_asr_cls.assert_called_with(language="ja")


class TestDedupBySentenceId:
    """Verify that incremental updates for the same sentence_id replace rather than duplicate."""

    def test_same_sentence_id_replaces_last_segment(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """ASR sends 3 updates for sentence_id=1 → only 1 segment, text = final version."""
        mock_asr = _make_asr_mock_with_duplicates([
            (1, "If"),
            (1, "If she"),
            (1, "If she gets the job she will celebrate."),
        ])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                for _ in range(3):
                    audio_b64 = base64.b64encode(b"audio").decode("utf-8")
                    ws.send_json({"type": "audio", "data": audio_b64})
                    time.sleep(0.1)

        state = session_store.get(session_id)
        assert len(state.segments) == 1, (
            f"Expected 1 segment after dedup, got {len(state.segments)}"
        )
        assert state.segments[0].text == "If she gets the job she will celebrate."

    def test_different_sentence_ids_create_separate_segments(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock
    ) -> None:
        """Two different sentence_ids → two segments; each gets final version."""
        mock_asr = _make_asr_mock_with_duplicates([
            (1, "Hello"),
            (1, "Hello world."),     # same sentence_id → replaces
            (2, "This"),
            (2, "This is new."),     # different sentence_id → new segment
        ])

        session_id = _create_session("en")

        with patch("routers.websocket.DashScopeASRClient", return_value=mock_asr):
            with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
                for _ in range(4):
                    audio_b64 = base64.b64encode(b"audio").decode("utf-8")
                    ws.send_json({"type": "audio", "data": audio_b64})
                    time.sleep(0.1)

        state = session_store.get(session_id)
        assert len(state.segments) == 2, (
            f"Expected 2 segments, got {len(state.segments)}"
        )
        assert state.segments[0].text == "Hello world."
        assert state.segments[1].text == "This is new."
