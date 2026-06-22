import { useEffect, useRef, useState } from 'react'
import BrowserCheck from './components/BrowserCheck'
import VocabularyCard from './components/VocabularyCard'
import TranscriptionItem from './components/TranscriptionItem'
import useSession from './hooks/useSession'
import useScreenCapture from './hooks/useScreenCapture'
import useWebSocket from './hooks/useWebSocket'
import useAudioSender from './hooks/useAudioSender'

// ---------------------------------------------------------------------------
// Skeleton placeholder for summarising state
// ---------------------------------------------------------------------------

function SkeletonCard() {
  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4 animate-pulse">
      <div className="h-5 bg-gray-200 rounded w-2/3 mb-2" />
      <div className="h-4 bg-gray-200 rounded w-1/2 mb-1" />
      <div className="h-4 bg-gray-200 rounded w-3/4" />
    </div>
  )
}

// ---------------------------------------------------------------------------
// Language selector
// ---------------------------------------------------------------------------

function LanguageSelector({ language, onChange, disabled }) {
  const langs = [
    { code: 'en', label: '英语' },
    { code: 'ja', label: '日语' },
  ]

  return (
    <div className="flex items-center gap-1 bg-gray-100 rounded-lg p-0.5">
      {langs.map(({ code, label }) => (
        <button
          key={code}
          disabled={disabled}
          onClick={() => onChange(code)}
          className={`px-3 py-1 rounded-md text-sm font-medium transition-colors
            ${disabled ? 'cursor-not-allowed opacity-50' : ''}
            ${
              language === code
                ? 'bg-white text-blue-600 shadow-sm'
                : 'text-gray-500 hover:text-gray-700'
            }`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------
// App
// ---------------------------------------------------------------------------

export default function App() {
  const {
    sessionId,
    status,
    language,
    segments,
    summary,
    error: sessionError,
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
    clearError: clearSessionError,
  } = useSession()

  // ------------------------------------------------------------------
  // Startup health check — verify backend is reachable
  // ------------------------------------------------------------------
  const [backendOnline, setBackendOnline] = useState(null) // null=checking, true=ok, false=down

  useEffect(() => {
    let cancelled = false
    async function check() {
      try {
        const res = await fetch('/api/health')
        if (!cancelled) {
          if (res.ok) {
            setBackendOnline(true)
          } else {
            console.error('[health-check] Backend returned', res.status)
            setBackendOnline(false)
          }
        }
      } catch (err) {
        if (!cancelled) {
          console.error('[health-check] Cannot reach backend:', err.message)
          setBackendOnline(false)
        }
      }
    }
    check()
    return () => { cancelled = true }
  }, [])

  // Screen capture
  const {
    mediaStream,
    error: captureError,
    warning: captureWarning,
    startCapture,
    stopCapture,
  } = useScreenCapture()

  // WebSocket — handle transcription push + error
  const handleTranscription = (segment) => {
    addSegment(segment)
  }

  // Dedicated WS error state (separate from session errors to avoid overwriting)
  const [wsError, setWsError] = useState(null)
  const handleWsError = (msg) => {
    setWsError(msg)
  }

  const { sendAudio, sendControl } = useWebSocket({
    sessionId,
    status,
    onTranscription: handleTranscription,
    onError: handleWsError,
  })

  // Audio pipeline: mediaStream → AudioWorklet → WebSocket
  useAudioSender({ status, mediaStream, sendAudio })

  // Poll summary when status becomes SUMMARIZING
  useEffect(() => {
    if (status !== 'SUMMARIZING') return
    const cancel = pollSummary()
    return cancel
  }, [status, pollSummary])

  // Autoplay-policy: resume AudioContext on first user interaction if needed
  const interactionHandledRef = useRef(false)
  useEffect(() => {
    if (interactionHandledRef.current) return
    interactionHandledRef.current = true
    // Modern browsers require a user gesture to create/resume AudioContext;
    // the "开始" button click serves that purpose.
  }, [])

  // ------------------------------------------------------------------
  // Merged error: session errors take precedence, then WS, then capture
  // ------------------------------------------------------------------
  const error = sessionError || wsError || captureError

  // Auto-dismiss error after 5 s
  useEffect(() => {
    if (!error) return
    const timer = setTimeout(() => clearSessionError(), 5000)
    return () => clearTimeout(timer)
  }, [error, clearSessionError])

  // ------------------------------------------------------------------
  // Derived booleans
  // ------------------------------------------------------------------
  const isIdle = status === 'IDLE'
  const isRecording = status === 'RECORDING'
  const isPaused = status === 'PAUSED'
  const isSummarizing = status === 'SUMMARIZING'
  const isDone = status === 'DONE'
  const isActive = isRecording || isPaused

  // ------------------------------------------------------------------
  // Handlers
  // ------------------------------------------------------------------

  const handleStart = async () => {
    // 1. Always create a fresh session when starting from IDLE.
    //    Reusing a stale sessionId (e.g. from a previous disconnect) would
    //    cause the backend to reject the WS connection with "Session is
    //    RECORDING, expected IDLE".
    const sid = await createSession()
    if (!sid) return

    // 2. Request screen capture
    const stream = await startCapture()
    if (!stream) {
      // User cancelled or permission denied — don't start recording
      return
    }

    // 3. Transition to RECORDING (triggers WS connect + audio pipeline)
    startRecording()
  }

  const handlePauseResume = () => {
    if (isRecording) {
      pauseRecording()
      sendControl('pause')
    } else if (isPaused) {
      resumeRecording()
      sendControl('resume')
    }
  }

  const handleStop = async () => {
    // 1. Stop screen capture
    stopCapture()

    // 2. Call backend stop API → SUMMARIZING
    await stopRecording()
  }

  const clearError = () => {
    clearSessionError()
    setWsError(null)
    // Also clear capture errors — they are set via useScreenCapture
  }

  // ------------------------------------------------------------------
  // Render
  // ------------------------------------------------------------------

  return (
    <BrowserCheck>
      <div className="flex flex-col h-screen bg-gray-50">
        {/* ---- Error banner ---- */}
        {error && (
          <div className="bg-red-50 border-b border-red-200 px-4 py-2 flex items-center justify-between shrink-0">
            <span className="text-red-700 text-sm">{error}</span>
            <button
              onClick={clearError}
              className="text-red-400 hover:text-red-600 text-lg leading-none ml-4"
              aria-label="关闭错误提示"
            >
              ×
            </button>
          </div>
        )}

        {/* ---- Warning banner (non-blocking) ---- */}
        {captureWarning && !error && (
          <div className="bg-yellow-50 border-b border-yellow-200 px-4 py-2 flex items-center justify-between shrink-0">
            <span className="text-yellow-700 text-sm">{captureWarning}</span>
            <button
              onClick={() => stopCapture()}
              className="text-yellow-400 hover:text-yellow-600 text-lg leading-none ml-4"
              aria-label="关闭警告"
            >
              ×
            </button>
          </div>
        )}

        {/* ---- Backend offline warning (shown on initial load if backend is down) ---- */}
        {backendOnline === false && !error && (
          <div className="bg-orange-50 border-b border-orange-200 px-4 py-3 flex items-center justify-between shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-lg">⚠️</span>
              <div>
                <p className="text-orange-800 text-sm font-medium">
                  无法连接到后端服务
                </p>
                <p className="text-orange-600 text-xs mt-0.5">
                  请确认后端已启动（在 backend/ 目录下执行{' '}
                  <code className="bg-orange-100 px-1 rounded">uvicorn main:app --port 8000</code>
                  ），然后刷新页面。
                </p>
              </div>
            </div>
            <button
              onClick={() => {
                setBackendOnline(null)
                fetch('/api/health')
                  .then((r) => setBackendOnline(r.ok))
                  .catch(() => setBackendOnline(false))
              }}
              className="px-3 py-1 text-sm font-medium text-orange-700 bg-orange-100 hover:bg-orange-200 rounded transition-colors shrink-0"
            >
              重新检测
            </button>
          </div>
        )}

        {/* ---- Top bar ---- */}
        <header className="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between shrink-0">
          <h1 className="text-xl font-bold text-gray-800">🐟 小鱼视频转写</h1>
          <LanguageSelector
            language={language}
            onChange={setLanguage}
            disabled={!isIdle}
          />
        </header>

        {/* ---- Main content ---- */}
        <main className="flex flex-1 overflow-hidden">
          {/* ======== LEFT COLUMN ======== */}
          <aside className="w-[40%] min-w-[360px] border-r border-gray-200 bg-white flex flex-col p-4 gap-4">
            {/* Preview area */}
            <div className="flex-1 bg-gray-900 rounded-lg flex items-center justify-center overflow-hidden relative">
              {isActive && mediaStream && (
                <video
                  ref={(el) => {
                    if (el) el.srcObject = mediaStream
                  }}
                  autoPlay
                  muted
                  playsInline
                  className="w-full h-full object-contain"
                />
              )}
              {isIdle && (
                <p className="text-gray-400 text-sm">
                  点击开始录制以预览
                </p>
              )}
              {isActive && !mediaStream && (
                <p className="text-gray-400 text-sm">
                  等待屏幕共享…
                </p>
              )}
              {isSummarizing && (
                <p className="text-gray-400 text-sm">正在生成词汇总结...</p>
              )}
              {isDone && (
                <p className="text-gray-400 text-sm">录制已完成</p>
              )}
            </div>

            {/* Control buttons */}
            <div className="flex items-center gap-3">
              <button
                onClick={handleStart}
                disabled={!isIdle}
                className="flex-1 py-2.5 rounded-lg font-medium text-white
                           bg-green-500 hover:bg-green-600
                           disabled:bg-gray-300 disabled:text-gray-500 disabled:cursor-not-allowed
                           transition-colors"
              >
                ▶ 开始
              </button>
              <button
                onClick={handlePauseResume}
                disabled={!isActive}
                className="flex-1 py-2.5 rounded-lg font-medium text-white
                           bg-yellow-500 hover:bg-yellow-600
                           disabled:bg-gray-300 disabled:text-gray-500 disabled:cursor-not-allowed
                           transition-colors"
              >
                {isPaused ? '▶ 继续' : '⏸ 暂停'}
              </button>
              <button
                onClick={handleStop}
                disabled={!isActive}
                className="flex-1 py-2.5 rounded-lg font-medium text-white
                           bg-red-500 hover:bg-red-600
                           disabled:bg-gray-300 disabled:text-gray-500 disabled:cursor-not-allowed
                           transition-colors"
              >
                ⏹ 停止
              </button>
            </div>
          </aside>

          {/* ======== RIGHT COLUMN ======== */}
          <section className="flex-1 flex flex-col overflow-hidden bg-gray-50">
            {/* Transcription area */}
            <div className="flex-1 overflow-y-auto p-4">
              <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-2">
                实时转写
              </h2>

              {isIdle && (
                <p className="text-gray-400 text-sm mt-4">等待开始录制…</p>
              )}

              {segments.length === 0 && !isIdle && (
                <p className="text-gray-400 text-sm mt-4">转写中…</p>
              )}

              {/* Continuous flowing text — segments are joined inline, no per-line timestamps */}
              <div className="text-sm text-gray-800 leading-relaxed">
                {segments.map((seg) => (
                  <TranscriptionItem
                    key={seg.id}
                    segment={seg}
                    onEdit={editSegment}
                    onDelete={deleteSegment}
                    editable={isDone}
                  />
                ))}
              </div>
            </div>

            {/* Vocabulary summary area */}
            <div className="border-t border-gray-200 bg-white p-4 max-h-[40%] overflow-y-auto">
              <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">
                重要词汇总结
              </h2>

              {isSummarizing && (
                <div className="grid grid-cols-2 gap-3">
                  <SkeletonCard />
                  <SkeletonCard />
                </div>
              )}

              {isDone && summary && (
                <div className="grid grid-cols-2 gap-3">
                  {summary.cards.map((card, idx) => (
                    <VocabularyCard
                      key={idx}
                      word={card.word}
                      translation={card.translation}
                      example={card.example}
                      reading={card.reading}
                    />
                  ))}
                  {summary.cards.length === 0 && (
                    <p className="text-gray-400 text-sm col-span-2">
                      暂无词汇总结
                    </p>
                  )}
                </div>
              )}

              {!isSummarizing && !isDone && (
                <p className="text-gray-400 text-sm">等待录制完成…</p>
              )}
            </div>
          </section>
        </main>

        {/* ---- Export button ---- */}
        <footer className="bg-white border-t border-gray-200 px-6 py-3 flex justify-end shrink-0">
          <button
            onClick={exportTxt}
            disabled={!isDone}
            className="px-6 py-2 rounded-lg font-medium text-white
                       bg-blue-500 hover:bg-blue-600
                       disabled:bg-gray-300 disabled:text-gray-500 disabled:cursor-not-allowed
                       transition-colors"
            title={!isDone ? '请等待转写完成' : ''}
          >
            📥 导出 TXT
          </button>
        </footer>
      </div>
    </BrowserCheck>
  )
}
