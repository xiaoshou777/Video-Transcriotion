"""Tests for WebSocket endpoint (routers/websocket.py).

Mocks the DashScope ASR client and persistent ffmpeg stream processor so tests
run without external dependencies.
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
# Fixtures: mock the external dependencies that websocket.py imports
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_ffmpeg_processor() -> AsyncMock:
    """Mock FFmpegStreamProcessor to return dummy PCM bytes.

    Returns the mock *instance* so tests can assert on ``process()`` calls.
    The mock class is patched at ``routers.websocket.FFmpegStreamProcessor``.
    """
    mock_instance = AsyncMock()
    mock_instance.start = AsyncMock()
    mock_instance.process = AsyncMock(return_value=b"\x00\x01" * 1000)  # 2000 bytes fake PCM
    mock_instance.stop = AsyncMock()
    mock_instance.is_alive = True

    mock_cls = MagicMock(return_value=mock_instance)
    with patch("routers.websocket.FFmpegStreamProcessor", mock_cls):
        yield mock_instance


@pytest.fixture
def mock_asr_client() -> AsyncMock:
    """Mock the DashScopeASRClient class and its instance.

    The mock instance's ``receive()`` is an async generator that yields
    nothing (simulates no ASR output from DashScope).
    """
    mock_instance = AsyncMock()
    mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
    mock_instance.__aexit__ = AsyncMock(return_value=None)

    # Set receive to be a real async generator function that yields nothing
    async def _empty_receive():
        if False:  # never runs
            yield  # pragma: no cover

    mock_instance.receive = _empty_receive

    with patch("routers.websocket.DashScopeASRClient", return_value=mock_instance):
        yield mock_instance


# ---------------------------------------------------------------------------
# Connection tests
# ---------------------------------------------------------------------------


class TestWebSocketConnection:
    def test_connect_valid_session(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Connecting to a valid IDLE session succeeds and transitions to RECORDING."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            state = session_store.get(session_id)
            assert state is not None
            assert state.status == "RECORDING"
            assert state.total_recorded_seconds == 0.0
            assert state.recording_start_time is not None

    def test_connect_invalid_session(self, client: TestClient) -> None:
        """Connecting with a non-existent session_id returns error and closes."""
        with client.websocket_connect("/ws/transcribe/nonexistent-id") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "error"
            assert "not found" in msg["message"].lower()
            with pytest.raises(Exception):
                ws.receive_json()

    def test_connect_done_session_rejected(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Connecting when session is DONE/SUMMARIZING returns error and closes."""
        session_id = _create_session("en")
        session_store.update(session_id, status="DONE")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "error"
            with pytest.raises(Exception):
                ws.receive_json()

    def test_reconnect_recording_session(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Reconnecting to a RECORDING session is allowed (disconnect/reconnect)."""
        session_id = _create_session("en")
        session_store.update(session_id, status="RECORDING")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            ws.send_json({"type": "control", "action": "pause"})
            time.sleep(0.05)
            state = session_store.get(session_id)
            assert state.status == "PAUSED"

    def test_reconnect_paused_session(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Reconnecting to a PAUSED session is allowed."""
        session_id = _create_session("en")
        session_store.update(session_id, status="PAUSED")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            time.sleep(0.05)
            state = session_store.get(session_id)
            assert state.status == "RECORDING"


# ---------------------------------------------------------------------------
# Control message tests
# ---------------------------------------------------------------------------


class TestWebSocketControl:
    def test_pause_resume_control(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Send pause → status=PAUSED; send resume → status=RECORDING."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            assert session_store.get(session_id).status == "RECORDING"

            ws.send_json({"type": "control", "action": "pause"})
            time.sleep(0.1)
            assert session_store.get(session_id).status == "PAUSED"

            ws.send_json({"type": "control", "action": "resume"})
            time.sleep(0.1)
            assert session_store.get(session_id).status == "RECORDING"

    def test_pause_only_valid_in_recording(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Pause control is ignored when not RECORDING."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            ws.send_json({"type": "control", "action": "pause"})
            time.sleep(0.1)
            assert session_store.get(session_id).status == "PAUSED"

            # Pause again — ignored (already PAUSED)
            ws.send_json({"type": "control", "action": "pause"})
            time.sleep(0.1)
            assert session_store.get(session_id).status == "PAUSED"

    def test_resume_only_valid_in_paused(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Resume control is ignored when not PAUSED."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            assert session_store.get(session_id).status == "RECORDING"
            ws.send_json({"type": "control", "action": "resume"})
            time.sleep(0.1)
            assert session_store.get(session_id).status == "RECORDING"


# ---------------------------------------------------------------------------
# Audio processing tests (with mocks)
# ---------------------------------------------------------------------------


class TestAudioProcessing:
    def test_audio_calls_ffmpeg_and_asr(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Audio messages trigger ffmpeg process → DashScope send_audio."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            raw_audio = b"\x00\x01\x02\x03"
            audio_b64 = base64.b64encode(raw_audio).decode("utf-8")
            ws.send_json({"type": "audio", "data": audio_b64})

            time.sleep(0.1)

        # Verify ffmpeg processor was started and process() was called
        mock_ffmpeg_processor.start.assert_called_once()
        mock_ffmpeg_processor.process.assert_called()
        assert mock_ffmpeg_processor.process.call_args[0][0] == raw_audio

        # Verify ASR received the PCM output
        mock_asr_client.send_audio.assert_called()

    def test_paused_ignores_audio(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Audio sent while PAUSED is not forwarded to ffmpeg/ASR."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            # Pause first
            ws.send_json({"type": "control", "action": "pause"})
            time.sleep(0.1)

            # Reset process() call count
            mock_ffmpeg_processor.process.reset_mock()

            # Send audio while paused
            audio_b64 = base64.b64encode(b"ignored").decode("utf-8")
            ws.send_json({"type": "audio", "data": audio_b64})
            time.sleep(0.1)

        # ffmpeg process() should NOT have been called for paused audio
        mock_ffmpeg_processor.process.assert_not_called()

    def test_invalid_base64_is_skipped(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Malformed base64 is logged and skipped, ffmpeg not called."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            ws.send_json({"type": "audio", "data": "!!!not-base64!!!"})
            time.sleep(0.1)

        # process() should not be called because base64 decode fails
        mock_ffmpeg_processor.process.assert_not_called()

    def test_audio_reaches_asr_after_ffmpeg(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """PCM output from ffmpeg is what gets sent to DashScope."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            audio_b64 = base64.b64encode(b"some audio").decode("utf-8")
            ws.send_json({"type": "audio", "data": audio_b64})
            time.sleep(0.1)

        # The ASR received the mock ffmpeg output (not the raw input)
        pcm_sent = mock_asr_client.send_audio.call_args[0][0]
        assert pcm_sent == mock_ffmpeg_processor.process.return_value


# ---------------------------------------------------------------------------
# Timestamp & recorded-seconds tests
# ---------------------------------------------------------------------------


class TestTimestampLogic:
    def test_total_recorded_seconds_skips_pause(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Paused time does not count toward total_recorded_seconds."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            before_pause = session_store.get(session_id).total_recorded_seconds

            # Pause and wait
            ws.send_json({"type": "control", "action": "pause"})
            time.sleep(0.5)

            # Resume
            ws.send_json({"type": "control", "action": "resume"})
            time.sleep(0.1)

            after_resume = session_store.get(session_id).total_recorded_seconds

            # Recorded seconds should not have grown during pause
            elapsed = after_resume - before_pause
            assert elapsed < 0.1, (
                f"total_recorded_seconds grew by {elapsed:.2f}s during pause"
            )

    def test_disconnect_updates_recorded_seconds(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """On disconnect while RECORDING, total_recorded_seconds is updated."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            seconds_before = session_store.get(session_id).total_recorded_seconds

        # After disconnect, time should have been accumulated
        state = session_store.get(session_id)
        assert state.total_recorded_seconds >= seconds_before

    def test_disconnect_does_not_auto_stop(
        self, client: TestClient, mock_ffmpeg_processor: AsyncMock, mock_asr_client: AsyncMock
    ) -> None:
        """Disconnect does NOT change status to SUMMARIZING or DONE."""
        session_id = _create_session("en")

        with client.websocket_connect(f"/ws/transcribe/{session_id}") as ws:
            pass

        state = session_store.get(session_id)
        assert state.status in ("RECORDING", "PAUSED"), (
            f"Expected RECORDING or PAUSED, got {state.status}"
        )
