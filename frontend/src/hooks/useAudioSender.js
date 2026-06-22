import { useRef, useCallback, useEffect } from 'react'

/**
 * useAudioSender — bridges screen-capture audio to the WebSocket.
 *
 * When `status` is RECORDING and a `mediaStream` is available:
 *   1. Creates an AudioContext
 *   2. Loads the AudioWorklet processor (public/audio-processor.js)
 *   3. Pipes the audio track through the worklet (Float32 → Int16 PCM)
 *   4. Sends Int16 PCM ArrayBuffers to the backend via `sendAudio`
 *
 * When paused: calls AudioContext.suspend() to stop processing.
 * When resumed: calls AudioContext.resume().
 * When stopped / no longer active: calls AudioContext.close() to release resources.
 *
 * @param {string}        status      — RECORDING / PAUSED / …
 * @param {MediaStream|null} mediaStream — from useScreenCapture
 * @param {function}      sendAudio   — from useWebSocket
 */
export default function useAudioSender({ status, mediaStream, sendAudio }) {
  const audioCtxRef = useRef(null)
  const sourceRef = useRef(null)
  const workletNodeRef = useRef(null)
  const workletLoadedRef = useRef(false)
  const sampleRateRef = useRef(48000) // default, updated when AudioContext is created

  // Track previous status so we can detect transitions
  const prevStatusRef = useRef(status)

  // ------------------------------------------------------------------
  // Teardown helper
  // ------------------------------------------------------------------

  const teardown = useCallback(() => {
    if (workletNodeRef.current) {
      try {
        workletNodeRef.current.port.onmessage = null
        workletNodeRef.current.disconnect()
      } catch (_e) {
        // Already disconnected
      }
      workletNodeRef.current = null
    }

    if (sourceRef.current) {
      try {
        sourceRef.current.disconnect()
      } catch (_e) {
        // Already disconnected
      }
      sourceRef.current = null
    }

    if (audioCtxRef.current) {
      const ctx = audioCtxRef.current
      audioCtxRef.current = null
      // close() returns a Promise; guard against mock returning undefined
      const result = ctx.close()
      if (result && typeof result.catch === 'function') {
        result.catch(() => {})
      }
    }

    workletLoadedRef.current = false
  }, [])

  // ------------------------------------------------------------------
  // Setup
  // ------------------------------------------------------------------

  const setup = useCallback(async () => {
    if (!mediaStream) return

    // Guard against double-setup
    if (audioCtxRef.current) return

    const audioTrack = mediaStream.getAudioTracks()[0]
    if (!audioTrack) return // no audio track — nothing to do

    try {
      const ctx = new AudioContext()
      audioCtxRef.current = ctx
      sampleRateRef.current = ctx.sampleRate

      // Load the AudioWorklet processor (only once per AudioContext)
      if (!workletLoadedRef.current) {
        await ctx.audioWorklet.addModule('/audio-processor.js')
        workletLoadedRef.current = true
      }

      const source = ctx.createMediaStreamSource(mediaStream)
      sourceRef.current = source

      const workletNode = new AudioWorkletNode(ctx, 'pcm-processor', {
        processorOptions: {},
      })
      workletNodeRef.current = workletNode

      // Forward Int16 PCM from the worklet thread → WebSocket
      workletNode.port.onmessage = (event) => {
        if (event.data) {
          sendAudio(event.data, sampleRateRef.current)
        }
      }

      // Connect the pipeline: source → worklet → (no output needed)
      source.connect(workletNode)

      // Start the context if it was suspended by the browser's autoplay policy
      if (ctx.state === 'suspended') {
        await ctx.resume()
      }
    } catch (err) {
      console.error('[useAudioSender] setup failed:', err)
      teardown()
    }
  }, [mediaStream, sendAudio, teardown])

  // ------------------------------------------------------------------
  // Effect: react to status & mediaStream changes
  // ------------------------------------------------------------------

  useEffect(() => {
    const prev = prevStatusRef.current
    prevStatusRef.current = status

    if (status === 'RECORDING' && mediaStream) {
      // Transitioning into recording
      setup()
    } else if (status === 'PAUSED') {
      // Pause audio processing
      if (audioCtxRef.current && audioCtxRef.current.state === 'running') {
        audioCtxRef.current.suspend().catch(() => {})
      }
    } else if (prev === 'PAUSED' && status === 'RECORDING') {
      // Resume from pause
      if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
        audioCtxRef.current.resume().catch(() => {})
      }
    } else if (
      status !== 'RECORDING' &&
      status !== 'PAUSED'
    ) {
      // Leaving active states entirely — full teardown
      teardown()
    }

    // IMPORTANT: no cleanup function here. We explicitly teardown above
    // when leaving active states, and via the unmount-only effect below.
    // React's cleanup on deps change would tear down before the new effect
    // runs, which breaks suspend/resume transitions.
  }, [status, mediaStream, setup, teardown])

  // Teardown on unmount
  useEffect(() => {
    return () => {
      teardown()
    }
  }, [teardown])

  // Teardown when mediaStream disappears mid-session
  useEffect(() => {
    if (!mediaStream && audioCtxRef.current) {
      teardown()
    }
  }, [mediaStream, teardown])
}
