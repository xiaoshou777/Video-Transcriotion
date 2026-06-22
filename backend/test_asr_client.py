"""Tests for asr_client.py — mock-only, no real DashScope API calls."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
import websockets

from asr_client import DashScopeASRClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_final_result(text: str) -> str:
    """Build a DashScope-style sentence-complete result JSON string.

    DashScope Paraformer real-time API uses ``sentence.sentence_end``
    (not ``result.is_final``) to mark completed sentences.
    """
    return json.dumps({
        "header": {"event": "result-generated", "task_id": "fake-task"},
        "payload": {
            "output": {
                "sentence": {
                    "text": text,
                    "sentence_end": True,
                }
            }
        },
    })


def _make_intermediate_result(text: str) -> str:
    """Build a DashScope-style intermediate (partial) result JSON string."""
    return json.dumps({
        "header": {"event": "result-generated", "task_id": "fake-task"},
        "payload": {
            "output": {
                "sentence": {
                    "text": text,
                    "sentence_end": False,
                }
            }
        },
    })


def _make_task_finished() -> str:
    """Build a DashScope task-finished event."""
    return json.dumps({
        "header": {"event": "task-finished", "task_id": "fake-task"},
        "payload": {},
    })


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestDashScopeASRClientInit:
    def test_initializes_with_language_en(self) -> None:
        """Client accepts language='en'."""
        client = DashScopeASRClient(language="en")
        assert client._language == "en"

    def test_initializes_with_language_ja(self) -> None:
        """Client accepts language='ja'."""
        client = DashScopeASRClient(language="ja")
        assert client._language == "ja"

    def test_rejects_unsupported_language(self) -> None:
        """Client raises ValueError for unsupported language."""
        with pytest.raises(ValueError, match="Unsupported language"):
            DashScopeASRClient(language="zh")


class TestDashScopeASRClientStartMessage:
    @pytest.mark.asyncio
    async def test_start_message_en_includes_language_hint(self) -> None:
        """The handshake message for English includes en language hint."""
        mock_ws = AsyncMock()
        mock_ws.recv = AsyncMock(
            side_effect=websockets.ConnectionClosed(None, None)
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="en") as asr:
                pass

        mock_connect.assert_called_once()
        # Verify the start message was sent
        assert mock_ws.send.call_count >= 1
        start_msg = json.loads(mock_ws.send.call_args_list[0][0][0])
        params = start_msg["payload"]["parameters"]
        assert "en" in params["language_hints"]

    @pytest.mark.asyncio
    async def test_start_message_ja_includes_language_hint(self) -> None:
        """The handshake message for Japanese includes ja language hint."""
        mock_ws = AsyncMock()
        mock_ws.recv = AsyncMock(
            side_effect=websockets.ConnectionClosed(None, None)
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="ja") as asr:
                pass

        start_msg = json.loads(mock_ws.send.call_args_list[0][0][0])
        params = start_msg["payload"]["parameters"]
        assert "ja" in params["language_hints"]


class TestDashScopeASRClientSendAudio:
    @pytest.mark.asyncio
    async def test_send_audio_sends_binary_frame(self) -> None:
        """send_audio sends PCM bytes as a binary WebSocket frame."""
        mock_ws = AsyncMock()
        mock_ws.recv = AsyncMock(
            side_effect=websockets.ConnectionClosed(None, None)
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="en") as asr:
                pcm_data = b"\x00\x01\x02\x03\x04\x05\x06\x07"
                await asr.send_audio(pcm_data)

        # Check that binary data was sent (exclude start/stop text messages)
        binary_sends = [
            call
            for call in mock_ws.send.call_args_list
            if isinstance(call[0][0], bytes)
        ]
        assert len(binary_sends) >= 1
        assert binary_sends[0][0][0] == pcm_data

    @pytest.mark.asyncio
    async def test_send_audio_before_connect_raises(self) -> None:
        """Calling send_audio outside the context manager raises RuntimeError."""
        client = DashScopeASRClient(language="en")
        with pytest.raises(RuntimeError, match="not connected"):
            await client.send_audio(b"data")


class TestDashScopeASRClientReceive:
    @pytest.mark.asyncio
    async def test_receive_returns_final_transcript(self) -> None:
        """receive() yields text only for final (is_final=True) results."""
        mock_ws = AsyncMock()
        # Sequence: intermediate → final → intermediate → final → closed
        mock_ws.recv = AsyncMock(
            side_effect=[
                _make_intermediate_result("parti"),  # skipped
                _make_final_result("This is a test."),  # yielded
                _make_intermediate_result("anoth"),  # skipped
                _make_final_result("Another sentence."),  # yielded
                websockets.ConnectionClosed(None, None),
            ]
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="en") as asr:
                results = [text async for text in asr.receive()]

        # Now yields ALL non-empty results (not just sentence_end), so
        # intermediate results are included too
        assert [r["text"] for r in results] == [
            "parti", "This is a test.", "anoth", "Another sentence.",
        ]

    @pytest.mark.asyncio
    async def test_receive_skips_non_result_events(self) -> None:
        """Non result-generated events are skipped."""
        mock_ws = AsyncMock()
        mock_ws.recv = AsyncMock(
            side_effect=[
                _make_task_finished(),  # not a result → skipped
                _make_final_result("One result."),
                websockets.ConnectionClosed(None, None),
            ]
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="en") as asr:
                results = [text async for text in asr.receive()]

        assert [r["text"] for r in results] == ["One result."]

    @pytest.mark.asyncio
    async def test_receive_skips_binary_frames(self) -> None:
        """Binary WebSocket frames from DashScope are skipped."""
        mock_ws = AsyncMock()
        mock_ws.recv = AsyncMock(
            side_effect=[
                b"\x00\x01binary-data",  # binary → skipped
                _make_final_result("After binary."),
                websockets.ConnectionClosed(None, None),
            ]
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="en") as asr:
                results = [text async for text in asr.receive()]

        assert [r["text"] for r in results] == ["After binary."]

    @pytest.mark.asyncio
    async def test_receive_before_connect_raises(self) -> None:
        """Calling receive outside the context manager raises RuntimeError."""
        client = DashScopeASRClient(language="en")
        with pytest.raises(RuntimeError, match="not connected"):
            async for _ in client.receive():
                pass


class TestDashScopeASRClientConnectionClosed:
    @pytest.mark.asyncio
    async def test_connection_closed_on_exit(self) -> None:
        """__aexit__ sends stop message and closes the WebSocket connection."""
        mock_ws = AsyncMock()
        mock_ws.recv = AsyncMock(
            side_effect=websockets.ConnectionClosed(None, None)
        )
        mock_connect = AsyncMock(return_value=mock_ws)

        with patch("asr_client.ws_client.connect", new=mock_connect):
            async with DashScopeASRClient(language="en") as asr:
                pass

        # Verify close was called after exiting context
        mock_ws.close.assert_called_once()

        # Verify stop message was sent (last text send should be finish-task)
        stop_sends = [
            json.loads(call[0][0])
            for call in mock_ws.send.call_args_list
            if isinstance(call[0][0], str)
        ]
        assert len(stop_sends) >= 2  # start + stop
        assert stop_sends[-1]["header"]["action"] == "finish-task"
