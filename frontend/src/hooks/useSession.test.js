import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import useSession from './useSession'

describe('useSession', () => {
  // ------------------------------------------------------------------
  // Initial state
  // ------------------------------------------------------------------

  it('has correct initial state — IDLE, language=en', () => {
    const { result } = renderHook(() => useSession())

    expect(result.current.status).toBe('IDLE')
    expect(result.current.language).toBe('en')
    expect(result.current.sessionId).toBeNull()
    expect(result.current.segments).toEqual([])
    expect(result.current.summary).toBeNull()
    expect(result.current.error).toBeNull()
  })

  // ------------------------------------------------------------------
  // Language switching
  // ------------------------------------------------------------------

  it('allows language change in IDLE state', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.setLanguage('ja')
    })

    expect(result.current.language).toBe('ja')
  })

  it('rejects language change outside IDLE state', () => {
    const { result } = renderHook(() => useSession())

    // Manually override status to RECORDING via startRecording
    act(() => {
      result.current.startRecording()
    })

    act(() => {
      result.current.setLanguage('ja')
    })

    // Language should still be the default 'en'
    expect(result.current.language).toBe('en')
  })

  // ------------------------------------------------------------------
  // Session creation
  // ------------------------------------------------------------------

  it('creates session via POST /api/session and sets sessionId', async () => {
    const mockSession = {
      session_id: 'abc-123-xyz',
      language: 'en',
      status: 'IDLE',
      segments: [],
      summary: null,
      created_at: '2026-06-09T10:00:00Z',
    }

    globalThis.fetch = vi.fn().mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve(mockSession),
    })

    const { result } = renderHook(() => useSession())

    await act(async () => {
      await result.current.createSession()
    })

    expect(result.current.sessionId).toBe('abc-123-xyz')
    expect(globalThis.fetch).toHaveBeenCalledWith(
      '/api/session',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  // ------------------------------------------------------------------
  // Valid state transitions
  // ------------------------------------------------------------------

  it('transitions IDLE → RECORDING via startRecording', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.startRecording()
    })

    expect(result.current.status).toBe('RECORDING')
  })

  it('transitions RECORDING → PAUSED via pauseRecording', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.startRecording()
    })
    act(() => {
      result.current.pauseRecording()
    })

    expect(result.current.status).toBe('PAUSED')
  })

  it('transitions PAUSED → RECORDING via resumeRecording', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.startRecording()
    })
    act(() => {
      result.current.pauseRecording()
    })
    act(() => {
      result.current.resumeRecording()
    })

    expect(result.current.status).toBe('RECORDING')
  })

  it('transitions RECORDING → SUMMARIZING via stopRecording', async () => {
    // First call = createSession, second call = stop
    globalThis.fetch = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: () =>
          Promise.resolve({
            session_id: 'stop-test-1',
            language: 'en',
            status: 'IDLE',
            segments: [],
            summary: null,
            created_at: '2026-06-09T10:00:00Z',
          }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve({ status: 'SUMMARIZING' }),
      })

    const { result } = renderHook(() => useSession())

    // Create session and transition to RECORDING
    await act(async () => {
      await result.current.createSession()
    })
    act(() => {
      result.current.startRecording()
    })

    // Now stop
    await act(async () => {
      await result.current.stopRecording()
    })

    expect(result.current.status).toBe('SUMMARIZING')
  })

  // ------------------------------------------------------------------
  // Invalid transition
  // ------------------------------------------------------------------

  it('ignores invalid transitions (IDLE → PAUSED)', () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.pauseRecording()
    })

    expect(result.current.status).toBe('IDLE')
    expect(warnSpy).toHaveBeenCalledWith(
      expect.stringContaining('Invalid state transition'),
    )

    warnSpy.mockRestore()
  })

  // ------------------------------------------------------------------
  // Polling summary
  // ------------------------------------------------------------------

  it('polls summary and updates to DONE when returned', async () => {
    vi.useFakeTimers()

    // Track calls: 1st = createSession, 2nd = poll→generating, 3rd = poll→done
    const fetchCalls = []
    globalThis.fetch = vi.fn().mockImplementation((url) => {
      fetchCalls.push(url)
      if (url === '/api/session') {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              session_id: 'poll-test-1',
              language: 'en',
              status: 'IDLE',
              segments: [],
              summary: null,
              created_at: '2026-06-09T10:00:00Z',
            }),
        })
      }
      // Summary endpoint
      if (fetchCalls.filter((u) => u.includes('/summary')).length === 1) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve({ status: 'generating' }),
        })
      }
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            status: 'done',
            summary: { cards: [], generated_at: '2026-06-09T10:00:00Z' },
          }),
      })
    })

    const { result } = renderHook(() => useSession())

    // Create session
    await act(async () => {
      await result.current.createSession()
    })
    expect(result.current.sessionId).toBe('poll-test-1')

    // Start polling
    act(() => {
      result.current.pollSummary()
    })

    // Advance past 2 intervals (2100ms) — the 2nd poll returns "done"
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100)
    })

    expect(result.current.status).toBe('DONE')
    expect(result.current.summary).toEqual({
      cards: [],
      generated_at: '2026-06-09T10:00:00Z',
    })

    vi.useRealTimers()
  })

  // ------------------------------------------------------------------
  // Edit / Delete segments (DONE-only guards)
  // ------------------------------------------------------------------

  it('does not edit segment when status is not DONE', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.editSegment('seg-1', 'new text')
    })

    // Segments unchanged — status is not DONE
    expect(result.current.segments).toEqual([])
  })

  it('does not delete segment when status is not DONE', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.deleteSegment('seg-1')
    })

    // Segments unchanged — status is not DONE
    expect(result.current.segments).toEqual([])
  })

  it('clearError clears the error state', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.clearError()
    })

    expect(result.current.error).toBeNull()
  })

  // ------------------------------------------------------------------
  // exportTxt
  // ------------------------------------------------------------------

  describe('exportTxt', () => {
    let createObjectURL
    let revokeObjectURL
    let createElementSpy

    beforeEach(() => {
      createObjectURL = vi.fn(() => 'blob:test-url')
      revokeObjectURL = vi.fn()
      globalThis.URL.createObjectURL = createObjectURL
      globalThis.URL.revokeObjectURL = revokeObjectURL
    })

    afterEach(() => {
      if (createElementSpy) createElementSpy.mockRestore()
    })

    it('creates a Blob and triggers download', async () => {
      const mockExportText = 'mock TXT content'

      globalThis.fetch = vi
        .fn()
        .mockResolvedValueOnce({
          ok: true,
          json: () =>
            Promise.resolve({
              session_id: 'export-test-id',
              language: 'en',
              status: 'IDLE',
              segments: [],
              summary: null,
              created_at: '2026-01-01T00:00:00Z',
            }),
        })
        .mockResolvedValueOnce({
          ok: true,
          blob: () => Promise.resolve(new Blob([mockExportText], { type: 'text/plain' })),
        })

      // Create a real <a> element so appendChild works in jsdom
      const realAnchor = document.createElement('a')
      const clickSpy = vi.spyOn(realAnchor, 'click')

      const origCreateElement = document.createElement.bind(document)
      createElementSpy = vi.spyOn(document, 'createElement').mockImplementation((tag) => {
        if (tag === 'a') return realAnchor
        return origCreateElement(tag)
      })

      const { result } = renderHook(() => useSession())

      await act(async () => {
        await result.current.createSession()
      })
      expect(result.current.sessionId).toBe('export-test-id')

      await act(async () => {
        await result.current.exportTxt()
      })

      // Verify fetch was called with the export URL
      const exportCalls = globalThis.fetch.mock.calls.filter(([url]) =>
        url.includes('/export'),
      )
      expect(exportCalls.length).toBe(1)
      expect(exportCalls[0][0]).toContain('export-test-id')
      expect(createObjectURL).toHaveBeenCalled()
      expect(createElementSpy).toHaveBeenCalledWith('a')
      expect(realAnchor.download).toBe('小鱼视频转写_导出.txt')
      expect(clickSpy).toHaveBeenCalled()
      expect(revokeObjectURL).toHaveBeenCalledWith('blob:test-url')
    })

    it('sets error when fetch fails', async () => {
      globalThis.fetch = vi
        .fn()
        .mockResolvedValueOnce({
          ok: true,
          json: () =>
            Promise.resolve({
              session_id: 'export-fail-id',
              language: 'en',
              status: 'IDLE',
              segments: [],
              summary: null,
              created_at: '2026-01-01T00:00:00Z',
            }),
        })
        .mockRejectedValueOnce(new Error('Network error'))

      const { result } = renderHook(() => useSession())

      await act(async () => {
        await result.current.createSession()
      })

      await act(async () => {
        await result.current.exportTxt()
      })

      expect(result.current.error).toBe('导出失败，请稍后重试')
    })
  })

  // ------------------------------------------------------------------
  // addSegment
  // ------------------------------------------------------------------

  it('addSegment appends a new segment to the list', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.addSegment({
        id: 'seg_001',
        startTime: '00:00:01.000',
        endTime: '00:00:02.000',
        text: 'Hello',
        language: 'en',
      })
    })

    expect(result.current.segments).toHaveLength(1)
    expect(result.current.segments[0].text).toBe('Hello')
  })

  it('addSegment replaces existing segment when same id arrives', () => {
    const { result } = renderHook(() => useSession())

    // First: add initial version of the segment
    act(() => {
      result.current.addSegment({
        id: 'seg_001',
        startTime: '00:00:01.000',
        endTime: '00:00:02.000',
        text: 'If she',
        language: 'en',
      })
    })
    expect(result.current.segments).toHaveLength(1)

    // Second: same id → replace, not append (incremental ASR update)
    act(() => {
      result.current.addSegment({
        id: 'seg_001',
        startTime: '00:00:01.000',
        endTime: '00:00:03.500',
        text: 'If she gets the job, she will celebrate.',
        language: 'en',
      })
    })

    // Should still be 1 segment, text updated
    expect(result.current.segments).toHaveLength(1)
    expect(result.current.segments[0].text).toBe(
      'If she gets the job, she will celebrate.',
    )
  })

  it('addSegment works regardless of state (always allowed)', () => {
    const { result } = renderHook(() => useSession())

    act(() => {
      result.current.addSegment({ id: 'seg_early', text: 'Early segment' })
    })

    expect(result.current.segments).toHaveLength(1)
  })
})
