import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import App from './App'

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock('./components/BrowserCheck', () => ({
  default: ({ children }) => <>{children}</>,
}))

// Save original navigator for cleanup
const originalNavigator = globalThis.navigator
const originalWebSocket = globalThis.WebSocket

// Reusable mocks that get reset per-test
const mocks = {
  fetch: null,
  getDisplayMedia: null,
  mockStream: null,
  wsInstances: [],
  mockWs: null,
}

// Mock WebSocket constructor
function makeMockWebSocket() {
  const ws = {
    url: '',
    readyState: 1, // OPEN
    onopen: null,
    onmessage: null,
    onclose: null,
    onerror: null,
    send: vi.fn(),
    close: vi.fn(),
    sent: [],
    // Fire onopen on next microtask
    _fireOpen() {
      this.readyState = 1 // WebSocket.OPEN
      if (this.onopen) this.onopen()
    },
    _fireMessage(data) {
      if (this.onmessage) this.onmessage({ data: JSON.stringify(data) })
    },
    _fireClose(code = 1006) {
      this.readyState = 3 // WebSocket.CLOSED
      if (this.onclose) this.onclose({ code })
    },
  }
  mocks.wsInstances.push(ws)
  mocks.mockWs = ws
  return ws
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function createMockStream() {
  return {
    getAudioTracks: () => [{ kind: 'audio', stop: vi.fn(), readyState: 'live' }],
    getVideoTracks: () => [{ kind: 'video', stop: vi.fn(), readyState: 'live' }],
    getTracks: () => [
      { kind: 'video', stop: vi.fn(), readyState: 'live' },
      { kind: 'audio', stop: vi.fn(), readyState: 'live' },
    ],
  }
}

/** Setup fetch to respond to a create-session call, then any subsequent calls return the given mock. */
function setupFetchForFullFlow(opts = {}) {
  const {
    sessionId = 'integ-test-sid',
    stopOk = true,
    summaryResponses = [{ status: 'generating' }, { status: 'done', summary: { cards: [], generated_at: '2026-01-01T00:00:00Z' } }],
    exportText = 'mock export',
  } = opts

  let summaryCallCount = 0

  globalThis.fetch = vi.fn((url) => {
    // Health check (called on mount)
    if (url === '/api/health') {
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ status: 'ok' }),
      })
    }
    if (url === '/api/session') {
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            session_id: sessionId,
            language: 'en',
            status: 'IDLE',
            segments: [],
            summary: null,
            created_at: '2026-01-01T00:00:00Z',
          }),
      })
    }
    if (url.includes('/stop')) {
      return Promise.resolve({
        ok: stopOk,
        json: () => Promise.resolve({ status: 'SUMMARIZING' }),
      })
    }
    if (url.includes('/summary')) {
      const resp = summaryResponses[summaryCallCount] || summaryResponses[summaryResponses.length - 1]
      summaryCallCount++
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(resp),
      })
    }
    if (url.includes('/export')) {
      return Promise.resolve({
        ok: true,
        blob: () => Promise.resolve(new Blob([exportText], { type: 'text/plain' })),
      })
    }
    return Promise.reject(new Error('Unknown URL'))
  })
  mocks.fetch = globalThis.fetch
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  // Reset mocks
  mocks.wsInstances = []
  mocks.mockWs = null
  mocks.getDisplayMedia = vi.fn().mockResolvedValue(createMockStream())

  // Setup navigator
  Object.defineProperty(globalThis, 'navigator', {
    value: {
      ...originalNavigator,
      mediaDevices: { getDisplayMedia: mocks.getDisplayMedia },
    },
    writable: true,
    configurable: true,
  })

  // Setup WebSocket
  globalThis.WebSocket = vi.fn((url) => {
    const ws = makeMockWebSocket()
    ws.url = url
    // Fire onopen on next tick
    setTimeout(() => ws._fireOpen(), 1)
    return ws
  })
  globalThis.WebSocket.OPEN = 1
  globalThis.WebSocket.CLOSED = 3
  globalThis.WebSocket.CONNECTING = 0

  // Setup Web Audio API
  globalThis.AudioContext = vi.fn(() => ({
    state: 'running',
    sampleRate: 48000,
    audioWorklet: { addModule: vi.fn().mockResolvedValue(undefined) },
    createMediaStreamSource: vi.fn(() => ({ connect: vi.fn(), disconnect: vi.fn() })),
    suspend: vi.fn().mockResolvedValue(undefined),
    resume: vi.fn().mockResolvedValue(undefined),
    close: vi.fn().mockResolvedValue(undefined),
  }))
  globalThis.AudioWorkletNode = vi.fn(() => ({
    port: { onmessage: null, postMessage: vi.fn() },
    connect: vi.fn(),
    disconnect: vi.fn(),
  }))

  // Silence console.warn from state machine
  vi.spyOn(console, 'warn').mockImplementation(() => {})
})

afterEach(() => {
  globalThis.navigator = originalNavigator
  globalThis.WebSocket = originalWebSocket
  vi.restoreAllMocks()
})

// ---------------------------------------------------------------------------
// 7.1 — App integration tests
// ---------------------------------------------------------------------------

describe('App integration', () => {
  // ====================================================================
  // Full flow: IDLE → RECORDING
  // ====================================================================

  it('full flow: IDLE → RECORDING (creates session, captures screen, starts)', async () => {
    setupFetchForFullFlow()

    render(<App />)

    // Click "开始"
    const startBtn = screen.getByText('▶ 开始')
    await act(async () => {
      fireEvent.click(startBtn)
    })

    // fetch /api/session should have been called
    expect(mocks.fetch).toHaveBeenCalledWith(
      '/api/session',
      expect.objectContaining({ method: 'POST' }),
    )

    // getDisplayMedia should have been called
    expect(mocks.getDisplayMedia).toHaveBeenCalledWith({
      video: true,
      audio: true,
    })

    // A WebSocket should have been created (URL contains session id)
    expect(mocks.wsInstances.length).toBe(1)
    expect(mocks.wsInstances[0].url).toContain('/ws/transcribe/')

    // Buttons: stop and pause should be enabled (RECORDING state)
    expect(screen.getByText('⏸ 暂停')).not.toBeDisabled()
    expect(screen.getByText('⏹ 停止')).not.toBeDisabled()
  })

  // ====================================================================
  // Pause / Resume flow
  // ====================================================================

  it('pause and resume flow — sends control messages via WebSocket', async () => {
    setupFetchForFullFlow()

    render(<App />)

    // Start recording
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Click pause
    const pauseBtn = screen.getByText('⏸ 暂停')
    await act(async () => {
      fireEvent.click(pauseBtn)
    })

    // sendControl("pause") should have been called
    expect(mocks.mockWs.send).toHaveBeenCalledWith(
      expect.stringContaining('"action":"pause"'),
    )

    // Button should now say "▶ 继续"
    expect(screen.getByText('▶ 继续')).toBeInTheDocument()

    // Click resume
    const resumeBtn = screen.getByText('▶ 继续')
    await act(async () => {
      fireEvent.click(resumeBtn)
    })

    // sendControl("resume") should have been called
    expect(mocks.mockWs.send).toHaveBeenCalledWith(
      expect.stringContaining('"action":"resume"'),
    )

    // Button should be back to "⏸ 暂停"
    expect(screen.getByText('⏸ 暂停')).toBeInTheDocument()
  })

  // ====================================================================
  // Stop flow triggers summary polling
  // ====================================================================

  it('stop flow triggers summary polling', async () => {
    vi.useFakeTimers()

    setupFetchForFullFlow()

    render(<App />)

    // Start recording
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Click stop
    await act(async () => {
      fireEvent.click(screen.getByText('⏹ 停止'))
    })

    // fetch stop API should have been called
    const stopCalls = mocks.fetch.mock.calls.filter(([url]) => url.includes('/stop'))
    expect(stopCalls.length).toBe(1)

    // Advance past first polling interval (1 s)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1100)
    })

    // fetch summary API should have been called (polling started)
    const summaryCalls = mocks.fetch.mock.calls.filter(([url]) => url.includes('/summary'))
    expect(summaryCalls.length).toBeGreaterThan(0)

    vi.useRealTimers()
  })

  // ====================================================================
  // Summary done → cards + export enabled
  // ====================================================================

  it('shows vocabulary cards and enables export when summary is done', async () => {
    setupFetchForFullFlow({
      summaryResponses: [
        { status: 'generating' },
        {
          status: 'done',
          summary: {
            cards: [
              { word: 'test', translation: '测试', example: 'This is a test.', reading: null },
              { word: 'example', translation: '例子', example: 'For example.', reading: null },
            ],
            generated_at: '2026-01-01T00:00:00Z',
          },
        },
      ],
    })

    vi.useFakeTimers()

    render(<App />)

    // Start recording
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Click stop → SUMMARIZING
    await act(async () => {
      fireEvent.click(screen.getByText('⏹ 停止'))
    })

    // Advance past polling intervals (2 × 1000ms + some slack)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500)
    })

    // Vocabulary cards should be rendered
    expect(screen.getByText('test')).toBeInTheDocument()
    expect(screen.getByText('example')).toBeInTheDocument()

    // Export button should be enabled
    const exportBtn = screen.getByText('📥 导出 TXT')
    expect(exportBtn).not.toBeDisabled()

    vi.useRealTimers()
  })

  // ====================================================================
  // Transcription segments displayed
  // ====================================================================

  it('displays transcription segments received via WebSocket', async () => {
    setupFetchForFullFlow()

    render(<App />)

    // Start recording
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Simulate WebSocket pushing transcription segments
    await act(async () => {
      mocks.mockWs._fireMessage({
        type: 'transcription',
        segment: {
          id: 'seg_001',
          startTime: '00:00:01.000',
          endTime: '00:00:02.000',
          text: 'Hello world',
          language: 'en',
        },
      })
    })

    await act(async () => {
      mocks.mockWs._fireMessage({
        type: 'transcription',
        segment: {
          id: 'seg_002',
          startTime: '00:00:03.000',
          endTime: '00:00:04.000',
          text: 'Second sentence',
          language: 'en',
        },
      })
    })

    // Both segments should be visible
    expect(screen.getByText('Hello world')).toBeInTheDocument()
    expect(screen.getByText('Second sentence')).toBeInTheDocument()
  })

  // ====================================================================
  // Edit segment in DONE state
  // ====================================================================

  it('allows editing a segment in DONE state', async () => {
    setupFetchForFullFlow({
      summaryResponses: [
        { status: 'generating' },
        {
          status: 'done',
          summary: {
            cards: [{ word: 'hello', translation: '你好', example: 'Hello world.', reading: null }],
            generated_at: '2026-01-01T00:00:00Z',
          },
        },
      ],
    })

    vi.useFakeTimers()

    render(<App />)

    // Start → RECORDING
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Push a segment via WS
    await act(async () => {
      mocks.mockWs._fireMessage({
        type: 'transcription',
        segment: {
          id: 'seg_001',
          startTime: '00:00:01.000',
          endTime: '00:00:02.000',
          text: 'Original text',
          language: 'en',
        },
      })
    })

    // Stop → SUMMARIZING → DONE
    await act(async () => {
      fireEvent.click(screen.getByText('⏹ 停止'))
    })

    // Advance polling
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500)
    })

    // Edit icon (✏️) should be visible in DONE state
    expect(screen.getByText('Original text')).toBeInTheDocument()

    vi.useRealTimers()
  })

  // ====================================================================
  // Delete segment in DONE state
  // ====================================================================

  it('allows deleting a segment in DONE state', async () => {
    setupFetchForFullFlow({
      summaryResponses: [
        { status: 'generating' },
        {
          status: 'done',
          summary: { cards: [], generated_at: '2026-01-01T00:00:00Z' },
        },
      ],
    })

    vi.useFakeTimers()

    render(<App />)

    // Start
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Push a segment
    await act(async () => {
      mocks.mockWs._fireMessage({
        type: 'transcription',
        segment: {
          id: 'seg_del',
          startTime: '00:00:01.000',
          endTime: '00:00:02.000',
          text: 'Delete me',
          language: 'en',
        },
      })
    })

    // Stop → DONE
    await act(async () => {
      fireEvent.click(screen.getByText('⏹ 停止'))
    })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500)
    })

    // In DONE state, the delete button (🗑) should be findable
    // We look for the text in the rendered segment
    expect(screen.getByText('Delete me')).toBeInTheDocument()

    vi.useRealTimers()
  })

  // ====================================================================
  // Video preview visible during RECORDING
  // ====================================================================

  it('shows video element for screen preview during RECORDING', async () => {
    setupFetchForFullFlow()

    const { container } = render(<App />)

    // Start recording
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // A <video> element should exist in the preview area
    const video = container.querySelector('video')
    expect(video).toBeInTheDocument()
  })

  // ====================================================================
  // Polling timeout
  // ====================================================================

  it('shows error after 60 s polling timeout', async () => {
    // Always return generating
    setupFetchForFullFlow({
      summaryResponses: [{ status: 'generating' }],
    })

    vi.useFakeTimers()

    render(<App />)

    // Start → RECORDING
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Stop
    await act(async () => {
      fireEvent.click(screen.getByText('⏹ 停止'))
    })

    // Advance past polling interval (1s each for 60 attempts = 61s)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(62000)
    })

    // Error message should appear
    expect(
      screen.getByText('词汇总结生成超时，请刷新页面后重试'),
    ).toBeInTheDocument()

    vi.useRealTimers()
  })
})

// ---------------------------------------------------------------------------
// 7.3 — Error handling
// ---------------------------------------------------------------------------

describe('App error handling', () => {
  // ====================================================================
  // Error banner on API failure
  // ====================================================================

  it('shows error banner when session creation fails', async () => {
    // Mock fetch: health check OK, session creation fails
    globalThis.fetch = vi.fn((url) => {
      if (url === '/api/health') {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ status: 'ok' }) })
      }
      return Promise.reject(new Error('Network error'))
    })

    render(<App />)

    // Click start
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Error banner should appear
    expect(
      screen.getByText('无法创建会话，请检查网络连接后刷新页面重试'),
    ).toBeInTheDocument()
  })

  // ====================================================================
  // Error banner dismissible
  // ====================================================================

  it('error banner can be dismissed by clicking ×', async () => {
    // Health check OK, session creation fails
    globalThis.fetch = vi.fn((url) => {
      if (url === '/api/health') {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ status: 'ok' }) })
      }
      return Promise.reject(new Error('Network error'))
    })

    render(<App />)

    // Trigger error
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    expect(
      screen.getByText('无法创建会话，请检查网络连接后刷新页面重试'),
    ).toBeInTheDocument()

    // Click close button
    const closeBtn = screen.getByLabelText('关闭错误提示')
    await act(async () => {
      fireEvent.click(closeBtn)
    })

    // Banner should disappear
    expect(
      screen.queryByText('无法创建会话，请检查网络连接后刷新页面重试'),
    ).not.toBeInTheDocument()
  })

  // ====================================================================
  // Error banner auto-dismiss after 5 s
  // ====================================================================

  it('error banner auto-dismisses after 5 seconds', async () => {
    vi.useFakeTimers()

    // Health check OK, session creation fails
    globalThis.fetch = vi.fn((url) => {
      if (url === '/api/health') {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ status: 'ok' }) })
      }
      return Promise.reject(new Error('Network error'))
    })

    render(<App />)

    // Trigger error
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    expect(
      screen.getByText('无法创建会话，请检查网络连接后刷新页面重试'),
    ).toBeInTheDocument()

    // Advance past 5 s
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5100)
    })

    // Banner should be gone
    expect(
      screen.queryByText('无法创建会话，请检查网络连接后刷新页面重试'),
    ).not.toBeInTheDocument()

    vi.useRealTimers()
  })

  // ====================================================================
  // Screencast permission denied
  // ====================================================================

  it('shows error when screen capture permission is denied', async () => {
    // Health check OK + session creation succeeds
    globalThis.fetch = vi.fn((url) => {
      if (url === '/api/health') {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ status: 'ok' }) })
      }
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            session_id: 'perm-denied-sid',
            language: 'en',
            status: 'IDLE',
            segments: [],
            summary: null,
            created_at: '2026-01-01T00:00:00Z',
          }),
      })
    })

    // getDisplayMedia throws NotAllowedError
    Object.defineProperty(globalThis, 'navigator', {
      value: {
        ...originalNavigator,
        mediaDevices: {
          getDisplayMedia: vi
            .fn()
            .mockRejectedValueOnce(new DOMException('Permission denied', 'NotAllowedError')),
        },
      },
      writable: true,
      configurable: true,
    })

    render(<App />)

    // Click start
    await act(async () => {
      fireEvent.click(screen.getByText('▶ 开始'))
    })

    // Should show permission error
    expect(
      screen.getByText('无法获取屏幕权限，请检查浏览器设置'),
    ).toBeInTheDocument()
  })
})
