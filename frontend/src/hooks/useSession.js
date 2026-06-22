import { useState, useCallback, useRef } from 'react'

// ---------------------------------------------------------------------------
// State machine
// ---------------------------------------------------------------------------

const VALID_TRANSITIONS = {
  IDLE: ['RECORDING'],
  RECORDING: ['PAUSED', 'SUMMARIZING'],
  PAUSED: ['RECORDING', 'SUMMARIZING'],
  SUMMARIZING: ['DONE'],
  DONE: [],
}

const INITIAL_STATE = {
  sessionId: null,
  status: 'IDLE',
  language: 'en',
  segments: [],
  summary: null,
  error: null,
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

/**
 * useSession — global state machine for a transcription session.
 *
 * Manages session lifecycle, enforces valid state transitions, and exposes
 * action creators that call the backend REST API.
 */
export default function useSession() {
  const [sessionId, setSessionId] = useState(INITIAL_STATE.sessionId)
  const [status, setStatus] = useState(INITIAL_STATE.status)
  const [language, setLanguageState] = useState(INITIAL_STATE.language)
  const [segments, setSegments] = useState(INITIAL_STATE.segments)
  const [summary, setSummary] = useState(INITIAL_STATE.summary)
  const [error, setError] = useState(INITIAL_STATE.error)

  // Keep a ref so polling can always read the latest sessionId
  const sessionIdRef = useRef(sessionId)
  sessionIdRef.current = sessionId

  // ------------------------------------------------------------------
  // Transition helper
  // ------------------------------------------------------------------

  const transition = useCallback((current, next) => {
    const allowed = VALID_TRANSITIONS[current]
    if (!allowed || !allowed.includes(next)) {
      console.warn(
        `[useSession] Invalid state transition: ${current} → ${next}`,
      )
      return false
    }
    return true
  }, [])

  // ------------------------------------------------------------------
  // Actions
  // ------------------------------------------------------------------

  /** Set the transcription language. Only allowed in IDLE. */
  const setLanguage = useCallback(
    (lang) => {
      if (status !== 'IDLE') {
        console.warn('[useSession] Cannot change language outside IDLE')
        return
      }
      if (lang !== 'en' && lang !== 'ja') return
      setLanguageState(lang)
    },
    [status],
  )

  /** Create a new session via POST /api/session. Returns the session ID on success, null on failure. */
  const createSession = useCallback(async () => {
    setError(null)
    try {
      const res = await fetch('/api/session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language }),
      })
      if (!res.ok) {
        // Differentiate server errors from validation errors
        if (res.status >= 500) {
          throw new Error('SERVER_ERROR')
        }
        if (res.status === 422) {
          throw new Error('VALIDATION_ERROR')
        }
        throw new Error(`Server responded with ${res.status}`)
      }
      const data = await res.json()
      setSessionId(data.session_id)
      return data.session_id
      // Status remains IDLE until startRecording is called
    } catch (err) {
      // Network error: backend unreachable or connection refused
      if (
        err instanceof TypeError &&
        (err.message === 'Failed to fetch' ||
          err.message.includes('NetworkError') ||
          err.message.includes('fetch'))
      ) {
        setError('无法连接到服务器，请确认后端已启动（端口 8000）后刷新页面重试')
        console.error('[useSession] createSession network error:', err.message)
        return null
      }
      // Server internal error
      if (err.message === 'SERVER_ERROR') {
        setError('服务器内部错误，请检查后端终端日志后重试')
        console.error('[useSession] createSession server error (5xx)')
        return null
      }
      // Fallback
      setError('无法创建会话，请检查网络连接后刷新页面重试')
      console.error('[useSession] createSession failed:', err)
      return null
    }
  }, [language])

  /** Transition to RECORDING. */
  const startRecording = useCallback(() => {
    if (!transition(status, 'RECORDING')) return
    setError(null)
    setStatus('RECORDING')
  }, [status, transition])

  /** Transition to PAUSED. */
  const pauseRecording = useCallback(() => {
    if (!transition(status, 'PAUSED')) return
    setStatus('PAUSED')
  }, [status, transition])

  /** Transition back to RECORDING. */
  const resumeRecording = useCallback(() => {
    if (!transition(status, 'RECORDING')) return
    setStatus('RECORDING')
  }, [status, transition])

  /** Stop recording — call the backend stop API. */
  const stopRecording = useCallback(async () => {
    if (!transition(status, 'SUMMARIZING')) return
    if (!sessionIdRef.current) return

    setStatus('SUMMARIZING')
    setError(null)
    try {
      const res = await fetch(`/api/session/${sessionIdRef.current}/stop`, {
        method: 'POST',
      })
      if (!res.ok) {
        if (res.status === 404) {
          throw new Error('Session not found on server — it may have expired')
        }
        throw new Error(`Server responded with ${res.status}`)
      }
    } catch (err) {
      if (err instanceof TypeError && err.message === 'Failed to fetch') {
        setError('无法连接到服务器，停止失败，请刷新页面重试')
      } else {
        setError('停止失败，请稍后重试')
      }
      console.error('[useSession] stopRecording failed:', err)
    }
  }, [status, transition])

  /**
   * Poll GET /api/session/{id}/summary until it returns done.
   * Returns a cleanup function to cancel the interval.
   */
  const pollSummary = useCallback(() => {
    if (!sessionIdRef.current) return () => {}

    let attempts = 0
    const MAX_ATTEMPTS = 60 // 60 seconds timeout

    const intervalId = setInterval(async () => {
      attempts++
      try {
        const res = await fetch(
          `/api/session/${sessionIdRef.current}/summary`,
        )
        if (!res.ok) return
        const data = await res.json()
        if (data.status === 'done') {
          clearInterval(intervalId)
          setSummary(data.summary)
          setStatus('DONE')
        }
      } catch (err) {
        console.error('[useSession] pollSummary error:', err)
      }

      if (attempts >= MAX_ATTEMPTS) {
        clearInterval(intervalId)
        setError('词汇总结生成超时，请刷新页面后重试')
      }
    }, 1000)

    return () => clearInterval(intervalId)
  }, [])

  /** Edit a local segment's text (DONE state only). */
  const editSegment = useCallback(
    (id, newText) => {
      if (status !== 'DONE') return
      setSegments((prev) =>
        prev.map((seg) =>
          seg.id === id ? { ...seg, text: newText } : seg,
        ),
      )
    },
    [status],
  )

  /** Delete a local segment (DONE state only). */
  const deleteSegment = useCallback(
    (id) => {
      if (status !== 'DONE') return
      setSegments((prev) => prev.filter((seg) => seg.id !== id))
    },
    [status],
  )

  /**
   * Add or update a transcription segment received from the WebSocket.
   *
   * When the backend sends an incremental update for the same sentence
   * (same segment ID), we replace the existing entry instead of appending
   * a duplicate.  This eliminates redundant "If" / "If she" / "If she gets"
   * near-copies from the transcript list.
   */
  const addSegment = useCallback((segment) => {
    setSegments((prev) => {
      const idx = prev.findIndex((s) => s.id === segment.id)
      if (idx >= 0) {
        // Replace existing segment (incremental update for same sentence)
        const updated = [...prev]
        updated[idx] = segment
        return updated
      }
      // New segment
      return [...prev, segment]
    })
  }, [])

  /**
   * Export the transcript as a TXT file via the backend export endpoint.
   * Creates a Blob, triggers a download, and cleans up.
   */
  const exportTxt = useCallback(async () => {
    if (!sessionIdRef.current) return

    setError(null)
    try {
      const res = await fetch(`/api/session/${sessionIdRef.current}/export`)
      if (!res.ok) {
        throw new Error(`Export failed with ${res.status}`)
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = '小鱼视频转写_导出.txt'
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (err) {
      setError('导出失败，请稍后重试')
      console.error('[useSession] exportTxt failed:', err)
    }
  }, [])

  /** Clear the global error. */
  const clearError = useCallback(() => setError(null), [])

  return {
    // State
    sessionId,
    status,
    language,
    segments,
    summary,
    error,
    // Actions
    setLanguage,
    createSession,
    startRecording,
    pauseRecording,
    resumeRecording,
    stopRecording,
    pollSummary,
    addSegment,
    editSegment,
    deleteSegment,
    exportTxt,
    clearError,
  }
}
