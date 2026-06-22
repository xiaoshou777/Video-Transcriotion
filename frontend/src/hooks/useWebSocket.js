import { useRef, useCallback, useEffect } from 'react'

const RECONNECT_MAX = 3
const RECONNECT_DELAY_MS = 2000
const HEARTBEAT_INTERVAL_MS = 30000

/**
 * useWebSocket — manages the backend WebSocket connection lifecycle.
 *
 * Connects when `status` becomes RECORDING (and `sessionId` is present),
 * disconnects when `status` leaves RECORDING/PAUSED. Supports automatic
 * reconnection (up to 3 attempts) and a configurable keep-alive heartbeat.
 *
 * @param {string|null} sessionId
 * @param {string}      status      — used to decide when to connect / disconnect
 * @param {function}    onTranscription — called with a segment object on receipt
 * @param {function}    onError     — called with a Chinese error message
 */
export default function useWebSocket({
  sessionId,
  status,
  onTranscription,
  onError,
}) {
  const wsRef = useRef(null)
  const reconnectCountRef = useRef(0)
  const reconnectTimerRef = useRef(null)
  const heartbeatTimerRef = useRef(null)
  const intentionalCloseRef = useRef(false)

  // Keep callbacks in refs so we don't re-register effect on every render
  const onTranscriptionRef = useRef(onTranscription)
  onTranscriptionRef.current = onTranscription
  const onErrorRef = useRef(onError)
  onErrorRef.current = onError

  // Keep status in a ref so the onclose handler always reads the latest value
  const statusRef = useRef(status)
  statusRef.current = status

  // Derive whether the connection should be alive
  const shouldConnect =
    (status === 'RECORDING' || status === 'PAUSED') && sessionId != null

  // ------------------------------------------------------------------
  // Heartbeat helpers
  // ------------------------------------------------------------------

  const stopHeartbeat = useCallback(() => {
    if (heartbeatTimerRef.current != null) {
      clearInterval(heartbeatTimerRef.current)
      heartbeatTimerRef.current = null
    }
  }, [])

  const startHeartbeat = useCallback(
    (ws) => {
      stopHeartbeat()
      heartbeatTimerRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'ping' }))
        }
      }, HEARTBEAT_INTERVAL_MS)
    },
    [stopHeartbeat],
  )

  // ------------------------------------------------------------------
  // Build URL
  // ------------------------------------------------------------------

  const buildUrl = useCallback(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${window.location.host}/ws/transcribe/${sessionId}`
  }, [sessionId])

  // ------------------------------------------------------------------
  // Connect
  // ------------------------------------------------------------------

  const connect = useCallback(() => {
    // Prevent duplicate connection
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) return

    intentionalCloseRef.current = false
    const url = buildUrl()
    const ws = new WebSocket(url)

    ws.onopen = () => {
      startHeartbeat(ws)
    }

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data)
        if (msg.type === 'transcription' && msg.segment) {
          onTranscriptionRef.current?.(msg.segment)
        } else if (msg.type === 'error') {
          // Server-side error — forward to onError callback
          console.error('[useWebSocket] Server error:', msg.message)
          onErrorRef.current?.(msg.message || '服务器错误')
        } else if (msg.type === 'warning') {
          // Server-side warning — forward to onError for display
          console.warn('[useWebSocket] Server warning:', msg.message)
          onErrorRef.current?.(msg.message)
        } else if (msg.type !== 'ping' && msg.type !== 'pong') {
          console.warn('[useWebSocket] Unknown message type:', msg.type)
        }
      } catch (_err) {
        // Ignore malformed messages
      }
    }

    ws.onclose = (_event) => {
      stopHeartbeat()
      wsRef.current = null

      // Don't reconnect if the close was intentional
      if (intentionalCloseRef.current) return

      // Only reconnect when we're still in an active state
      const currentStatus = statusRef.current
      if (currentStatus !== 'RECORDING' && currentStatus !== 'PAUSED') {
        return
      }

      if (reconnectCountRef.current < RECONNECT_MAX) {
        reconnectCountRef.current++
        reconnectTimerRef.current = setTimeout(() => {
          connect()
        }, RECONNECT_DELAY_MS)
      } else {
        onErrorRef.current?.('连接已断开，请检查网络后刷新页面重试')
      }
    }

    ws.onerror = () => {
      // onclose will fire after onerror — let the reconnect logic live there
    }

    wsRef.current = ws
  }, [buildUrl, startHeartbeat, stopHeartbeat])

  // ------------------------------------------------------------------
  // Disconnect
  // ------------------------------------------------------------------

  const disconnect = useCallback(() => {
    intentionalCloseRef.current = true

    if (reconnectTimerRef.current != null) {
      clearTimeout(reconnectTimerRef.current)
      reconnectTimerRef.current = null
    }
    reconnectCountRef.current = 0
    stopHeartbeat()

    if (wsRef.current) {
      // onclose won't try to reconnect because intentionalCloseRef is set
      wsRef.current.close(1000)
      wsRef.current = null
    }
  }, [stopHeartbeat])

  // ------------------------------------------------------------------
  // Effect: connect / disconnect based on status
  // ------------------------------------------------------------------

  useEffect(() => {
    if (shouldConnect) {
      connect()
    } else {
      disconnect()
    }
    return () => {
      disconnect()
    }
  }, [shouldConnect, connect, disconnect])

  // ------------------------------------------------------------------
  // Public API
  // ------------------------------------------------------------------

  /**
   * Encode an ArrayBuffer to base64 and send as an audio message.
   * @param {ArrayBuffer} audioChunk - Int16 PCM audio data
   * @param {number} [sampleRate] - Browser AudioContext sample rate
   */
  const sendAudio = useCallback((audioChunk, sampleRate) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return

    const bytes = new Uint8Array(audioChunk)
    // Convert to base64 in chunks to avoid call-stack overflow on large buffers
    let binary = ''
    const CHUNK = 8192
    for (let i = 0; i < bytes.length; i += CHUNK) {
      binary += String.fromCharCode(...bytes.subarray(i, i + CHUNK))
    }
    const base64 = btoa(binary)

    wsRef.current.send(
      JSON.stringify({ type: 'audio', data: base64, sampleRate: sampleRate || 48000 }),
    )
  }, [])

  /**
   * Send a control message (pause / resume).
   */
  const sendControl = useCallback((action) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return
    wsRef.current.send(JSON.stringify({ type: 'control', action }))
  }, [])

  return { sendAudio, sendControl }
}
