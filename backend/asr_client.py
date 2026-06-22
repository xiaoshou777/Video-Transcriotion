"""DashScope real-time speech recognition client.

Wraps DashScope's WebSocket streaming ASR API in an async context manager.
Audio is sent as PCM 16kHz mono s16le binary frames; recognition results
are received as JSON text frames with transcription text.
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import AsyncIterator, Optional

import websockets
import websockets.asyncio.client as ws_client
from websockets.exceptions import ConnectionClosed

from config import settings

logger = logging.getLogger(__name__)

# DashScope real-time ASR WebSocket endpoint
DASHSCOPE_ASR_WS_URL = "wss://dashscope.aliyuncs.com/api-ws/v1/inference/"

# Model mapping per language
_MODEL_EN = "paraformer-realtime-v2"
_MODEL_JA = "paraformer-realtime-v2"  # same model, language controlled via parameter


class DashScopeASRClient:
    """Async context manager for DashScope real-time speech recognition.

    Usage::

        async with DashScopeASRClient(language="en") as asr:
            asr.send_audio(pcm_bytes)
            async for text in asr.receive():
                print(text)
    """

    def __init__(self, language: str) -> None:
        """Initialise the client.

        Args:
            language: "en" for English or "ja" for Japanese.
        """
        if language not in ("en", "ja"):
            raise ValueError(f"Unsupported language: {language}")
        self._language = language
        self._ws: Optional[ws_client.WebSocketClientProtocol] = None
        self._task_id: str = str(uuid.uuid4())

    async def __aenter__(self) -> DashScopeASRClient:
        """Connect to DashScope and send the start-of-stream task configuration."""
        api_key = settings.dashscope_api_key
        headers = {"Authorization": f"Bearer {api_key}"}

        logger.debug("Connecting to DashScope ASR (lang=%s, task=%s)", self._language, self._task_id)

        self._ws = await ws_client.connect(DASHSCOPE_ASR_WS_URL, additional_headers=headers)

        # Send start-of-stream task message
        start_msg = self._build_start_message()
        await self._ws.send(json.dumps(start_msg))
        logger.info(
            "DashScope ASR start message sent (task=%s, model=%s, lang=%s)",
            self._task_id,
            start_msg["payload"]["model"],
            start_msg["payload"]["parameters"].get("language_hints", []),
        )

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Send stop signal and close the DashScope WebSocket connection."""
        if self._ws is not None:
            try:
                # Send finish/stop message
                stop_msg = self._build_stop_message()
                await self._ws.send(json.dumps(stop_msg))
                logger.debug("DashScope ASR stop message sent (task=%s)", self._task_id)
            except Exception:
                logger.warning("Error sending stop message", exc_info=True)
            finally:
                await self._ws.close()
                self._ws = None
                logger.debug("DashScope ASR connection closed (task=%s)", self._task_id)

    async def send_audio(self, pcm_bytes: bytes) -> None:
        """Send PCM 16kHz mono s16le audio data to DashScope.

        Sends the audio as a binary WebSocket frame.

        Args:
            pcm_bytes: Raw PCM 16kHz mono s16le audio data.
        """
        if self._ws is None:
            raise RuntimeError("DashScopeASRClient is not connected")
        await self._ws.send(pcm_bytes)

    async def receive(self) -> AsyncIterator[str]:
        """Async iterator yielding final transcription texts from DashScope.

        Only yields results with ``isFinal: true``; intermediate (partial)
        results are consumed and discarded silently.

        Yields:
            str: The transcribed text for a final result segment.
        """
        if self._ws is None:
            raise RuntimeError("DashScopeASRClient is not connected")

        _msg_count = 0
        while True:
            try:
                raw = await self._ws.recv()
            except ConnectionClosed:
                logger.info(
                    "DashScope ASR connection closed (task=%s, msgs_received=%d)",
                    self._task_id, _msg_count,
                )
                return

            _msg_count += 1

            # DashScope may send binary (audio echo / status) or text (results)
            if isinstance(raw, bytes):
                if _msg_count <= 3:
                    logger.info(
                        "DashScope binary msg #%d (task=%s, len=%d)",
                        _msg_count, self._task_id, len(raw),
                    )
                continue

            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning(
                    "Unparseable JSON from DashScope ASR: %.200s (task=%s)",
                    raw, self._task_id,
                )
                continue

            # Log the first few messages in detail to understand DashScope's format
            if _msg_count <= 5:
                logger.info(
                    "DashScope raw msg #%d (task=%s): %s",
                    _msg_count, self._task_id,
                    msg,
                )
            elif msg.get("header", {}).get("event") == "result-generated":
                # Log just key fields for later result-generated messages
                logger.info(
                    "DashScope result msg #%d (task=%s): payload=%.200s",
                    _msg_count, self._task_id,
                    str(msg.get("payload", {})),
                )

            text = self._extract_transcript(msg)
            if text is not None:
                yield text

    # ------------------------------------------------------------------
    # Message builders — DashScope protocol
    # ------------------------------------------------------------------

    def _build_start_message(self) -> dict:
        """Build the start-of-stream task message for DashScope.

        Enables accuracy-improving features supported by paraformer-realtime-v2:

        * **VAD** (Voice Activity Detection) — filters silence/noise so the
          model only processes actual speech, improving accuracy.
        * **Disfluency removal** — strips filler words ("um", "uh", "er").
        * **Punctuation prediction** — adds periods, commas, question marks.
        * **Inverse text normalization (ITN)** — converts spoken numbers
          ("one hundred") to digits ("100"), dates, times, etc.
        * **Semantic punctuation** — context-aware punctuation placement.
        """
        language_hint = "en" if self._language == "en" else "ja"
        model = _MODEL_EN if self._language == "en" else _MODEL_JA
        return {
            "header": {
                "task_id": self._task_id,
                "action": "run-task",
                "streaming": "duplex",
            },
            "payload": {
                "task_group": "audio",
                "task": "asr",
                "function": "recognition",
                "model": model,
                "parameters": {
                    "format": "pcm",
                    "sample_rate": 16000,
                    "language_hints": [language_hint],
                    # Accuracy optimisations
                    "vad_enabled": True,
                    "disfluency_removal_enabled": True,
                    "punctuation_prediction_enabled": True,
                    "inverse_text_normalization_enabled": True,
                    "semantic_punctuation_enabled": True,
                },
                "input": {},
            },
        }

    def _build_stop_message(self) -> dict:
        """Build the finish-task message for DashScope."""
        return {
            "header": {
                "task_id": self._task_id,
                "action": "finish-task",
                "streaming": "duplex",
            },
            "payload": {},
        }

    @staticmethod
    def _extract_transcript(msg: dict) -> Optional[dict]:
        """Extract transcription info from a DashScope result message.

        DashScope Paraformer sends incremental sentence updates. We return
        a dict with ``text``, ``sentence_id``, and ``sentence_end`` so the
        receiver can deduplicate by sentence_id and mark final sentences.

        Returns:
            A dict with keys ``text``, ``sentence_id``, ``sentence_end``,
            or None if the message contains no displayable text.
        """
        header = msg.get("header", {})
        if header.get("event") != "result-generated":
            return None

        sentence = msg.get("payload", {}).get("output", {}).get("sentence", {})
        text = sentence.get("text", "")
        if not text.strip():
            return None

        return {
            "text": text.strip(),
            "sentence_id": sentence.get("sentence_id", 0),
            "sentence_end": sentence.get("sentence_end", False),
        }
