import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import useScreenCapture from './useScreenCapture'

const originalNavigator = globalThis.navigator

describe('useScreenCapture', () => {
  let mockGetDisplayMedia
  let mockStream
  let mockAudioTrack
  let mockVideoTrack

  beforeEach(() => {
    mockAudioTrack = {
      kind: 'audio',
      stop: vi.fn(),
      readyState: 'live',
      label: 'System Audio',
    }
    mockVideoTrack = {
      kind: 'video',
      stop: vi.fn(),
      readyState: 'live',
      label: 'Screen',
    }
    mockStream = {
      getAudioTracks: vi.fn(() => [mockAudioTrack]),
      getVideoTracks: vi.fn(() => [mockVideoTrack]),
      getTracks: vi.fn(() => [mockVideoTrack, mockAudioTrack]),
    }

    mockGetDisplayMedia = vi.fn().mockResolvedValue(mockStream)

    Object.defineProperty(globalThis, 'navigator', {
      value: {
        ...originalNavigator,
        mediaDevices: {
          getDisplayMedia: mockGetDisplayMedia,
        },
      },
      writable: true,
      configurable: true,
    })
  })

  afterEach(() => {
    globalThis.navigator = originalNavigator
    vi.restoreAllMocks()
  })

  // ------------------------------------------------------------------
  // Happy path
  // ------------------------------------------------------------------

  it('calls getDisplayMedia with video:true and audio:true', async () => {
    const { result } = renderHook(() => useScreenCapture())

    await act(async () => {
      await result.current.startCapture()
    })

    expect(mockGetDisplayMedia).toHaveBeenCalledWith({
      video: true,
      audio: true,
    })
  })

  it('sets mediaStream on successful capture', async () => {
    const { result } = renderHook(() => useScreenCapture())

    await act(async () => {
      await result.current.startCapture()
    })

    expect(result.current.mediaStream).toBe(mockStream)
  })

  it('returns the stream from startCapture', async () => {
    const { result } = renderHook(() => useScreenCapture())

    let returned
    await act(async () => {
      returned = await result.current.startCapture()
    })

    expect(returned).toBe(mockStream)
  })

  // ------------------------------------------------------------------
  // AbortError — user cancelled
  // ------------------------------------------------------------------

  it('returns null on AbortError without throwing', async () => {
    mockGetDisplayMedia.mockRejectedValueOnce(
      new DOMException('User cancelled', 'AbortError'),
    )

    const { result } = renderHook(() => useScreenCapture())

    let returned
    await act(async () => {
      returned = await result.current.startCapture()
    })

    expect(returned).toBeNull()
    expect(result.current.error).toBeNull()
    expect(result.current.mediaStream).toBeNull()
  })

  // ------------------------------------------------------------------
  // NotSupportedError
  // ------------------------------------------------------------------

  it('sets error on NotSupportedError', async () => {
    mockGetDisplayMedia.mockRejectedValueOnce(
      new DOMException('Not supported', 'NotSupportedError'),
    )

    const { result } = renderHook(() => useScreenCapture())

    await act(async () => {
      await result.current.startCapture()
    })

    expect(result.current.error).toBe(
      '当前浏览器不支持屏幕分享功能，请使用 Chrome 或 Edge 浏览器',
    )
    expect(result.current.mediaStream).toBeNull()
  })

  // ------------------------------------------------------------------
  // Generic error
  // ------------------------------------------------------------------

  it('sets generic error for other DOMExceptions', async () => {
    mockGetDisplayMedia.mockRejectedValueOnce(
      new DOMException('Some other error', 'SecurityError'),
    )

    const { result } = renderHook(() => useScreenCapture())

    await act(async () => {
      await result.current.startCapture()
    })

    expect(result.current.error).toBe(
      '无法获取屏幕权限，请检查浏览器设置',
    )
  })

  // ------------------------------------------------------------------
  // stopCapture
  // ------------------------------------------------------------------

  it('stops all tracks on stopCapture', async () => {
    const { result } = renderHook(() => useScreenCapture())

    await act(async () => {
      await result.current.startCapture()
    })

    act(() => {
      result.current.stopCapture()
    })

    expect(mockAudioTrack.stop).toHaveBeenCalled()
    expect(mockVideoTrack.stop).toHaveBeenCalled()
    expect(result.current.mediaStream).toBeNull()
    expect(result.current.warning).toBeNull()
    expect(result.current.error).toBeNull()
  })

  // ------------------------------------------------------------------
  // No audio track warning
  // ------------------------------------------------------------------

  it('sets warning when no audio track is present', async () => {
    mockStream.getAudioTracks = vi.fn(() => [])

    const { result } = renderHook(() => useScreenCapture())

    await act(async () => {
      await result.current.startCapture()
    })

    expect(result.current.warning).toBe(
      '未检测到系统音频，请确认勾选了「分享系统音频」',
    )
    // MediaStream should still be set (video still works)
    expect(result.current.mediaStream).toBe(mockStream)
  })
})
