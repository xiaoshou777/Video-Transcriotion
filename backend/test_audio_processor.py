"""Tests for audio_processor.py."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from audio_processor import convert_to_pcm


def make_mock_process(returncode: int = 0, stdout: bytes = b"", stderr: bytes = b"") -> AsyncMock:
    """Build a mock asyncio subprocess with the given return values."""
    proc = AsyncMock()
    proc.returncode = returncode
    proc.communicate = AsyncMock(return_value=(stdout, stderr))
    proc.wait = AsyncMock()
    return proc


class TestConvertToPcm:
    """Tests for convert_to_pcm()."""

    @pytest.mark.asyncio
    async def test_converts_audio_successfully(self) -> None:
        """convert_to_pcm returns ffmpeg stdout bytes on success."""
        # For 1 second of 16kHz mono s16le: 16000 * 2 = 32000 bytes
        expected_output = b"\x00\x01" * 16000  # 32000 bytes

        mock_proc = make_mock_process(returncode=0, stdout=expected_output)

        with patch("audio_processor.asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            result = await convert_to_pcm(b"fake-audio-data")

        # Verify ffmpeg was called with correct args
        mock_exec.assert_called_once()
        call_args = mock_exec.call_args[0]
        assert "ffmpeg" in call_args[0] or call_args[0] == "ffmpeg"

        # Verify output
        assert result == expected_output
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_output_length_matches_expected_pcm_size(self) -> None:
        """1 second of 16kHz mono s16le should be ~32000 bytes."""
        expected_output = b"\x00\x01" * 16000  # 32000 bytes

        mock_proc = make_mock_process(returncode=0, stdout=expected_output)

        with patch("audio_processor.asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await convert_to_pcm(b"some-audio")

        # 16000 Hz * 1 second * 2 bytes/sample = 32000 bytes
        assert len(result) == 16000 * 1 * 2

    @pytest.mark.asyncio
    async def test_empty_input_raises_value_error(self) -> None:
        """Passing empty bytes raises ValueError before spawning ffmpeg."""
        with pytest.raises(ValueError, match="must not be empty"):
            await convert_to_pcm(b"")

    @pytest.mark.asyncio
    async def test_ffmpeg_nonzero_exit_raises_runtime_error(self) -> None:
        """ffmpeg returning non-zero exit code raises RuntimeError."""
        mock_proc = make_mock_process(returncode=1, stdout=b"", stderr=b"Invalid data")

        with patch("audio_processor.asyncio.create_subprocess_exec", return_value=mock_proc):
            with pytest.raises(RuntimeError, match="ffmpeg conversion failed"):
                await convert_to_pcm(b"corrupt-audio")

    @pytest.mark.asyncio
    async def test_timeout_raises_timeout_error(self) -> None:
        """ffmpeg timing out raises TimeoutError."""
        from unittest.mock import MagicMock

        mock_proc = MagicMock()
        mock_proc.returncode = None
        mock_proc.communicate = AsyncMock(side_effect=asyncio.TimeoutError)
        mock_proc.wait = AsyncMock()

        with patch("audio_processor.asyncio.create_subprocess_exec", return_value=mock_proc):
            with pytest.raises(TimeoutError, match="timed out"):
                await convert_to_pcm(b"some-audio", timeout=0.1)

        # Verify process was killed
        mock_proc.kill.assert_called_once()

    @pytest.mark.asyncio
    async def test_passes_audio_to_stdin(self) -> None:
        """convert_to_pcm passes input_bytes to ffmpeg stdin via communicate()."""
        input_data = b"\x00\x01\x02\x03"
        output_data = b"\x04\x05" * 1000

        mock_proc = make_mock_process(returncode=0, stdout=output_data)

        with patch("audio_processor.asyncio.create_subprocess_exec", return_value=mock_proc):
            await convert_to_pcm(input_data)

        mock_proc.communicate.assert_called_once_with(input_data)

    @pytest.mark.asyncio
    async def test_converts_non_standard_sample_rate(self) -> None:
        """Input can be non-16kHz; ffmpeg handles resampling."""
        output_data = b"\x00\x01" * 8000  # 0.5 seconds worth

        mock_proc = make_mock_process(returncode=0, stdout=output_data)

        with patch("audio_processor.asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await convert_to_pcm(b"44100hz-stereo-audio")

        assert len(result) > 0
