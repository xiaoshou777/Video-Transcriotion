"""Audio processing via ffmpeg subprocess.

Converts arbitrary audio input to 16kHz mono 16-bit PCM (s16le) format
required by the DashScope ASR service.

Two interfaces are provided:

1. ``convert_to_pcm()`` — one-shot function, spawns ffmpeg per call.
   Suitable for batch processing where the overhead is amortised.

2. ``FFmpegStreamProcessor`` — persistent ffmpeg subprocess that lives for
   the duration of a recording session.  Audio is fed in chunks and
   resampled output is read back continuously.  Eliminates per-chunk
   process-spawn overhead (~50-100 ms on Windows), which is critical for
   real-time streaming where audio arrives in small chunks many times per
   second.
"""

from __future__ import annotations

import asyncio
import logging

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# One-shot ffmpeg wrapper (kept for backward compatibility and batch use)
# ---------------------------------------------------------------------------


async def convert_to_pcm(
    input_bytes: bytes,
    input_sample_rate: int = 48000,
    timeout: float = 5.0,
) -> bytes:
    """Convert raw Int16 PCM audio to 16kHz mono s16le PCM via ffmpeg.

    The input is raw Int16 PCM (no container header) from the browser's
    AudioWorklet, sampled at ``input_sample_rate`` Hz (typically 44100 or
    48000).  ffmpeg needs the input format explicitly specified because raw
    PCM cannot be auto-detected.

    Args:
        input_bytes: Raw Int16 PCM audio samples (no WAV/container header).
        input_sample_rate: Sample rate of the input PCM in Hz.
        timeout: Maximum seconds to wait for ffmpeg to complete.

    Returns:
        PCM 16kHz mono s16le audio bytes.

    Raises:
        ValueError: If ``input_bytes`` is empty.
        RuntimeError: If ffmpeg exits with a non-zero return code.
        TimeoutError: If ffmpeg does not complete within ``timeout`` seconds.
    """
    if not input_bytes:
        raise ValueError("Input audio bytes must not be empty")

    logger.debug(
        "Launching ffmpeg for PCM conversion (%d input bytes, %d Hz → 16000 Hz)",
        len(input_bytes), input_sample_rate,
    )

    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-f", "s16le",           # input: raw signed 16-bit little-endian PCM
        "-ar", str(input_sample_rate),  # input sample rate (from browser)
        "-ac", "1",              # input: mono
        "-i", "pipe:0",          # read raw PCM from stdin
        "-ar", "16000",          # output: 16 kHz
        "-ac", "1",              # output: mono
        "-f", "s16le",           # output: raw PCM
        "pipe:1",                # write to stdout
        "-loglevel", "error",    # only log errors
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(input_bytes),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        logger.error("ffmpeg timed out after %.1f seconds", timeout)
        proc.kill()
        await proc.wait()
        raise TimeoutError(f"ffmpeg conversion timed out after {timeout} seconds")

    if proc.returncode != 0:
        error_text = stderr.decode("utf-8", errors="replace") if stderr else "unknown error"
        logger.error("ffmpeg exited with code %d: %s", proc.returncode, error_text)
        raise RuntimeError(f"ffmpeg conversion failed (exit {proc.returncode}): {error_text}")

    logger.debug("ffmpeg conversion complete: %d output bytes", len(stdout))
    return stdout


# ---------------------------------------------------------------------------
# Persistent ffmpeg stream processor
# ---------------------------------------------------------------------------


class FFmpegStreamProcessor:
    """Persistent ffmpeg subprocess for real-time audio resampling.

    Starts ffmpeg **once** and keeps it running for the duration of a
    recording session.  Audio chunks are written to stdin and resampled
    output is read back from stdout — no per-chunk spawn overhead.

    Both input and output are raw s16le mono PCM; the only transformation
    is sample-rate conversion (``input_rate`` → 16000 Hz).  This means the
    output/input byte ratio is fixed at ``16000 / input_rate``, which lets
    us read exactly the expected number of output bytes after each write.

    Usage::

        proc = FFmpegStreamProcessor()
        await proc.start(input_sample_rate=48000)
        pcm_16k = await proc.process(audio_chunk)
        ...
        await proc.stop()
    """

    # Low-latency ffmpeg flags for streaming scenarios
    _FFMPEG_FLAGS = [
        "-fflags", "nobuffer",     # disable input buffering
        "-flags", "low_delay",     # minimise encoder delay
        "-avioflags", "direct",    # reduce I/O buffering
    ]

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._input_rate: int = 48000
        self._started: bool = False
        self._total_in: int = 0
        self._total_out: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def start(self, input_sample_rate: int = 48000) -> None:
        """Launch the persistent ffmpeg subprocess.

        Args:
            input_sample_rate: Sample rate of the incoming PCM audio in Hz
                (typically the browser's ``AudioContext.sampleRate``).
        """
        if self._started:
            raise RuntimeError("FFmpegStreamProcessor already started")

        self._input_rate = input_sample_rate

        logger.info(
            "Starting persistent ffmpeg (input=%d Hz → output=16000 Hz)",
            input_sample_rate,
        )

        # fmt: off
        cmd = [
            "ffmpeg",
            *self._FFMPEG_FLAGS,
            "-f", "s16le",
            "-ar", str(input_sample_rate),
            "-ac", "1",
            "-i", "pipe:0",
            "-ar", "16000",
            "-ac", "1",
            "-f", "s16le",
            "pipe:1",
            "-loglevel", "error",
        ]
        # fmt: on

        self._proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._started = True
        self._total_in = 0
        self._total_out = 0

    async def process(self, input_bytes: bytes) -> bytes:
        """Feed a chunk of audio to ffmpeg and return the resampled output.

        Args:
            input_bytes: Raw Int16 PCM audio at ``input_sample_rate`` Hz.

        Returns:
            Raw Int16 PCM audio at 16000 Hz.

        Raises:
            RuntimeError: If ``start()`` hasn't been called, or if ffmpeg
                has exited unexpectedly.
        """
        if not self._started or self._proc is None:
            raise RuntimeError("FFmpegStreamProcessor not started")
        if self._proc.stdin is None or self._proc.stdout is None:
            raise RuntimeError("ffmpeg process pipes are closed")

        if not input_bytes:
            return b""

        # Write to ffmpeg stdin
        self._proc.stdin.write(input_bytes)
        await self._proc.stdin.drain()

        self._total_in += len(input_bytes)

        # Read the corresponding resampled output.
        # For raw PCM the byte ratio is fixed:  out / in = 16000 / input_rate
        expected_out = int(len(input_bytes) * 16000 / self._input_rate)
        expected_out -= expected_out % 2  # keep int16 alignment

        if expected_out == 0:
            return b""

        try:
            data = await asyncio.wait_for(
                self._proc.stdout.readexactly(expected_out),
                timeout=5.0,
            )
        except asyncio.IncompleteReadError as exc:
            # ffmpeg produced fewer bytes than expected — partial read
            logger.warning(
                "ffmpeg partial read: expected=%d, got=%d",
                expected_out, len(exc.partial),
            )
            data = exc.partial
        except asyncio.TimeoutError:
            logger.error(
                "ffmpeg read timeout (expected=%d bytes, total_in=%d, total_out=%d)",
                expected_out, self._total_in, self._total_out,
            )
            raise TimeoutError("ffmpeg stream read timed out")

        self._total_out += len(data)
        return data

    async def stop(self) -> None:
        """Close stdin, wait for ffmpeg to exit, and clean up."""
        if not self._started or self._proc is None:
            return

        logger.info(
            "Stopping persistent ffmpeg (total_in=%d, total_out=%d)",
            self._total_in, self._total_out,
        )

        try:
            if self._proc.stdin is not None:
                self._proc.stdin.close()
        except Exception:
            pass

        try:
            await asyncio.wait_for(self._proc.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            logger.warning("ffmpeg did not exit gracefully, killing")
            self._proc.kill()
            await self._proc.wait()

        self._proc = None
        self._started = False

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    @property
    def is_alive(self) -> bool:
        """Return True if the ffmpeg subprocess is running."""
        return self._started and self._proc is not None and self._proc.returncode is None
