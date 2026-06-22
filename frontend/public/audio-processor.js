/**
 * AudioWorklet processor — converts Float32 audio samples to Int16 PCM.
 *
 * Runs in a dedicated audio rendering thread. Accumulates samples across
 * multiple process() calls into a buffer of TARGET_SIZE (4096 samples ≈ 85ms
 * at 48kHz) before posting to the main thread — this reduces WebSocket
 * message frequency from ~375/sec (128-sample browser default) to ~12/sec,
 * dramatically cutting per-message overhead (base64, JSON, ffmpeg spawn).
 *
 * Conversion: Float32 [-1, 1] → Int16 [-32768, 32767] little-endian.
 */
const TARGET_SIZE = 4096

class PcmProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    this._buffer = new Float32Array(TARGET_SIZE)
    this._offset = 0
  }

  process(inputs) {
    const input = inputs[0]
    if (!input || input.length === 0) {
      return true
    }

    const channel = input[0] // first channel only (mono source)
    if (!channel || channel.length === 0) {
      return true
    }

    // Accumulate samples into the buffer
    for (let i = 0; i < channel.length && this._offset < TARGET_SIZE; i++) {
      this._buffer[this._offset++] = channel[i]
    }

    // When buffer is full, convert to Int16 and post to main thread
    if (this._offset >= TARGET_SIZE) {
      this._flush()
    }

    // Keep the processor alive
    return true
  }

  /**
   * Convert accumulated Float32 samples to Int16 PCM and post to main thread.
   * Uses zero-copy transfer via postMessage(buffer, [buffer]).
   */
  _flush() {
    const n = this._offset
    if (n === 0) return

    const buffer = new ArrayBuffer(n * 2)
    const view = new DataView(buffer)
    for (let i = 0; i < n; i++) {
      // Clamp to avoid overflow, then scale to int16 range
      const clamped = Math.max(-1, Math.min(1, this._buffer[i]))
      const int16 = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff
      view.setInt16(i * 2, int16, true) // little-endian
    }

    // Zero-copy transfer: buffer is detached after postMessage
    this.port.postMessage(buffer, [buffer])
    this._offset = 0
  }
}

registerProcessor('pcm-processor', PcmProcessor)
