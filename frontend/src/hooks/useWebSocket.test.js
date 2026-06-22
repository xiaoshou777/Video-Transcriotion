import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import useWebSocket from './useWebSocket'

describe('useWebSocket', () => {
  let mockWs
  let wsInstances

  const MockWebSocket = vi.fn(function (url) {
    this.url = url
    this.readyState = WebSocket.CONNECTING
    this.onopen = null
    this.onmessage = null
    this.onclose = null
    this.onerror = null
    this.sent = []

    this.send = vi.fn((data) => {
      this.sent.push(data)
    })

    this.close = vi.fn((code) => {
      this.closeCode = code || 1000
      this.readyState = WebSocket.CLOSED
      // Fire onclose asynchronously to mimic real browser behaviour
      setTimeout(() => {
        if (this.onclose) {
          this.onclose({ code: this.closeCode })
        }
      }, 0)
    })

    // Simulate successful connection after a microtask
    setTimeout(() => {
      this.readyState = WebSocket.OPEN
      if (this.onopen) this.onopen()
    }, 0)

    wsInstances.push(this)
    mockWs = this
  })

  beforeEach(() => {
    wsInstances = []
    mockWs = null
    vi.useFakeTimers()
    globalThis.WebSocket = MockWebSocket
    vi.spyOn(console, 'warn').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  /**
   * Advance fake timers enough to let the mock WebSocket's setTimeout(0)
   * fire (onopen / onclose) WITHOUT hitting the 30 s heartbeat interval.
   */
  const flushMicrotasks = async () => {
    await act(async () => {
      // Advance by 5 ms — enough for all setTimeout(0) to fire,
      // but far short of the 30 000 ms heartbeat interval.
      await vi.advanceTimersByTimeAsync(5)
    })
  }

  // ------------------------------------------------------------------
  // Connection lifecycle
  // ------------------------------------------------------------------

  it('creates WebSocket when status becomes RECORDING with sessionId', async () => {
    const { rerender } = renderHook(
      ({ sessionId, status }) =>
        useWebSocket({ sessionId, status, onTranscription: vi.fn() }),
      {
        initialProps: { sessionId: null, status: 'IDLE' },
      },
    )

    expect(wsInstances.length).toBe(0)

    rerender({ sessionId: 'test-123', status: 'RECORDING' })

    await flushMicrotasks()

    expect(wsInstances.length).toBe(1)
    expect(wsInstances[0].url).toContain('/ws/transcribe/test-123')
  })

  it('does not create WebSocket when RECORDING but no sessionId', async () => {
    renderHook(() =>
      useWebSocket({
        sessionId: null,
        status: 'RECORDING',
        onTranscription: vi.fn(),
      }),
    )

    await flushMicrotasks()
    expect(wsInstances.length).toBe(0)
  })

  it('closes WebSocket when status changes to SUMMARIZING', async () => {
    const { rerender } = renderHook(
      ({ sessionId, status }) =>
        useWebSocket({ sessionId, status, onTranscription: vi.fn() }),
      {
        initialProps: { sessionId: 'test-456', status: 'RECORDING' },
      },
    )

    await flushMicrotasks()
    expect(wsInstances.length).toBe(1)
    expect(wsInstances[0].readyState).toBe(WebSocket.OPEN)

    rerender({ sessionId: 'test-456', status: 'SUMMARIZING' })

    await flushMicrotasks()
    expect(wsInstances[0].close).toHaveBeenCalled()
  })

  // ------------------------------------------------------------------
  // sendAudio
  // ------------------------------------------------------------------

  it('sends audio message with base64-encoded data', async () => {
    const { result } = renderHook(() =>
      useWebSocket({
        sessionId: 'test-audio',
        status: 'RECORDING',
        onTranscription: vi.fn(),
      }),
    )

    await flushMicrotasks()

    const buffer = new ArrayBuffer(4)
    const view = new Uint8Array(buffer)
    view.set([0x00, 0x01, 0x02, 0x03])

    act(() => {
      result.current.sendAudio(buffer)
    })

    expect(mockWs.send).toHaveBeenCalled()

    const sent = JSON.parse(mockWs.sent[0])
    expect(sent.type).toBe('audio')
    expect(sent.data).toBeTruthy()

    // Verify it's valid base64 and decodes to our bytes
    const decoded = Uint8Array.from(atob(sent.data), (c) => c.charCodeAt(0))
    expect([...decoded]).toEqual([0, 1, 2, 3])
  })

  it('does not send audio when WebSocket is not open', async () => {
    const { result } = renderHook(() =>
      useWebSocket({
        sessionId: null,
        status: 'IDLE',
        onTranscription: vi.fn(),
      }),
    )

    await flushMicrotasks()

    act(() => {
      result.current.sendAudio(new ArrayBuffer(4))
    })

    // No WebSocket was ever created, so send should be a no-op
    expect(wsInstances.length).toBe(0)
  })

  // ------------------------------------------------------------------
  // sendControl
  // ------------------------------------------------------------------

  it('sends pause control message', async () => {
    const { result } = renderHook(() =>
      useWebSocket({
        sessionId: 'test-ctrl',
        status: 'RECORDING',
        onTranscription: vi.fn(),
      }),
    )

    await flushMicrotasks()

    act(() => {
      result.current.sendControl('pause')
    })

    const sent = JSON.parse(mockWs.sent[0])
    expect(sent.type).toBe('control')
    expect(sent.action).toBe('pause')
  })

  it('sends resume control message', async () => {
    const { result } = renderHook(() =>
      useWebSocket({
        sessionId: 'test-ctrl',
        status: 'RECORDING',
        onTranscription: vi.fn(),
      }),
    )

    await flushMicrotasks()

    act(() => {
      result.current.sendControl('resume')
    })

    const sent = JSON.parse(mockWs.sent[0])
    expect(sent.type).toBe('control')
    expect(sent.action).toBe('resume')
  })

  // ------------------------------------------------------------------
  // Receive transcription
  // ------------------------------------------------------------------

  it('calls onTranscription when receiving a transcription message', async () => {
    const onTranscription = vi.fn()

    renderHook(() =>
      useWebSocket({
        sessionId: 'test-rx',
        status: 'RECORDING',
        onTranscription,
      }),
    )

    await flushMicrotasks()

    const segment = {
      id: 'seg_001',
      startTime: '00:00:01.000',
      endTime: '00:00:03.000',
      text: 'Hello world',
      language: 'en',
    }

    act(() => {
      mockWs.onmessage({
        data: JSON.stringify({ type: 'transcription', segment }),
      })
    })

    expect(onTranscription).toHaveBeenCalledWith(segment)
  })

  // ------------------------------------------------------------------
  // Reconnection
  // ------------------------------------------------------------------

  it('reconnects up to 3 times when connection drops while RECORDING', async () => {
    const onError = vi.fn()

    renderHook(() =>
      useWebSocket({
        sessionId: 'test-reconnect',
        status: 'RECORDING',
        onTranscription: vi.fn(),
        onError,
      }),
    )

    await flushMicrotasks()
    expect(wsInstances.length).toBe(1)
    // onopen has fired → reconnectCountRef is now 0

    // --- 1st drop: should reconnect after 2s ---
    act(() => {
      wsInstances[0].onclose({ code: 1006 })
    })
    await flushMicrotasks()

    // Advance past RECONNECT_DELAY (2000 ms)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2005)
    })
    await flushMicrotasks()
    expect(wsInstances.length).toBe(2)
    expect(onError).not.toHaveBeenCalled()

    // --- 2nd drop ---
    act(() => {
      wsInstances[1].onclose({ code: 1006 })
    })
    await flushMicrotasks()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2005)
    })
    await flushMicrotasks()
    expect(wsInstances.length).toBe(3)

    // --- 3rd drop ---
    act(() => {
      wsInstances[2].onclose({ code: 1006 })
    })
    await flushMicrotasks()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2005)
    })
    await flushMicrotasks()
    expect(wsInstances.length).toBe(4)

    // --- 4th drop: max retries exhausted → onError ---
    act(() => {
      wsInstances[3].onclose({ code: 1006 })
    })
    await flushMicrotasks()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2005)
    })
    await flushMicrotasks()

    expect(onError).toHaveBeenCalledWith(
      '连接已断开，请检查网络后刷新页面重试',
    )
  })
})
