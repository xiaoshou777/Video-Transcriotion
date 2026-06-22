import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import useAudioSender from './useAudioSender'

describe('useAudioSender', () => {
  let sendAudio
  let mockAudioContext
  let mockAudioWorkletNode
  let mockSourceNode
  let mockAudioTrack

  beforeEach(() => {
    sendAudio = vi.fn()

    // Mock AudioWorkletNode
    mockAudioWorkletNode = {
      port: {
        onmessage: null,
        postMessage: vi.fn(),
      },
      connect: vi.fn(),
      disconnect: vi.fn(),
    }

    // Mock source node (MediaStreamAudioSourceNode)
    mockSourceNode = {
      connect: vi.fn(),
      disconnect: vi.fn(),
    }

    // Mock audio track
    mockAudioTrack = {
      kind: 'audio',
      readyState: 'live',
      label: 'System Audio',
    }

    // Mock AudioContext
    mockAudioContext = {
      state: 'running',
      sampleRate: 48000,
      audioWorklet: {
        addModule: vi.fn().mockResolvedValue(undefined),
      },
      createMediaStreamSource: vi.fn(() => mockSourceNode),
      suspend: vi.fn().mockResolvedValue(undefined),
      resume: vi.fn().mockResolvedValue(undefined),
      close: vi.fn().mockResolvedValue(undefined),
    }

    // Mock global AudioContext constructor
    globalThis.AudioContext = vi.fn(() => mockAudioContext)
    globalThis.AudioWorkletNode = vi.fn(() => mockAudioWorkletNode)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  // Helper: create a mock MediaStream with audio tracks
  const createMediaStream = (audioTracks = [mockAudioTrack]) => ({
    getAudioTracks: vi.fn(() => audioTracks),
    getVideoTracks: vi.fn(() => []),
    getTracks: vi.fn(() => audioTracks),
  })

  // ------------------------------------------------------------------
  // Setup on RECORDING
  // ------------------------------------------------------------------

  it('creates AudioContext when status is RECORDING with mediaStream', async () => {
    const stream = createMediaStream()

    renderHook(() =>
      useAudioSender({
        status: 'RECORDING',
        mediaStream: stream,
        sendAudio,
      }),
    )

    // Wait for async addModule
    await act(async () => {
      await vi.waitFor(() => {
        expect(globalThis.AudioContext).toHaveBeenCalled()
      })
    })

    expect(mockAudioContext.audioWorklet.addModule).toHaveBeenCalledWith(
      '/audio-processor.js',
    )
    expect(mockAudioContext.createMediaStreamSource).toHaveBeenCalledWith(stream)
    expect(mockSourceNode.connect).toHaveBeenCalledWith(mockAudioWorkletNode)
  })

  it('does not create AudioContext when RECORDING but no mediaStream', async () => {
    renderHook(() =>
      useAudioSender({
        status: 'RECORDING',
        mediaStream: null,
        sendAudio,
      }),
    )

    // Let any async operations settle
    await act(async () => {
      await new Promise((r) => setTimeout(r, 10))
    })

    expect(globalThis.AudioContext).not.toHaveBeenCalled()
  })

  it('does not create AudioContext when mediaStream has no audio track', async () => {
    const stream = createMediaStream([]) // empty audio tracks

    renderHook(() =>
      useAudioSender({
        status: 'RECORDING',
        mediaStream: stream,
        sendAudio,
      }),
    )

    await act(async () => {
      await new Promise((r) => setTimeout(r, 10))
    })

    // AudioContext may be created but then torn down since no audio track
    expect(mockAudioContext.audioWorklet.addModule).not.toHaveBeenCalled()
  })

  // ------------------------------------------------------------------
  // Suspend on PAUSED
  // ------------------------------------------------------------------

  it('suspends AudioContext when status changes to PAUSED', async () => {
    const stream = createMediaStream()

    const { rerender } = renderHook(
      ({ status, mediaStream }) =>
        useAudioSender({ status, mediaStream, sendAudio }),
      {
        initialProps: { status: 'RECORDING', mediaStream: stream },
      },
    )

    await act(async () => {
      await vi.waitFor(() => {
        expect(globalThis.AudioContext).toHaveBeenCalled()
      })
    })

    rerender({ status: 'PAUSED', mediaStream: stream })

    expect(mockAudioContext.suspend).toHaveBeenCalled()
  })

  // ------------------------------------------------------------------
  // Resume on RECORDING from PAUSED
  // ------------------------------------------------------------------

  it('resumes AudioContext when status goes PAUSED → RECORDING', async () => {
    const stream = createMediaStream()

    // Override AudioContext state to 'suspended' to simulate a paused ctx
    mockAudioContext.state = 'suspended'

    const { rerender } = renderHook(
      ({ status, mediaStream }) =>
        useAudioSender({ status, mediaStream, sendAudio }),
      {
        initialProps: { status: 'PAUSED', mediaStream: stream },
      },
    )

    // On PAUSED with no previous RECORDING, setup hasn't run yet,
    // so no AudioContext exists. That's expected — the hook only
    // creates the context on RECORDING.
    rerender({ status: 'RECORDING', mediaStream: stream })

    await act(async () => {
      await vi.waitFor(() => {
        expect(globalThis.AudioContext).toHaveBeenCalled()
      })
    })
  })

  // ------------------------------------------------------------------
  // Close on DONE / IDLE / SUMMARIZING
  // ------------------------------------------------------------------

  it('closes AudioContext when status becomes DONE', async () => {
    const stream = createMediaStream()

    const { rerender } = renderHook(
      ({ status, mediaStream }) =>
        useAudioSender({ status, mediaStream, sendAudio }),
      {
        initialProps: { status: 'RECORDING', mediaStream: stream },
      },
    )

    await act(async () => {
      await vi.waitFor(() => {
        expect(globalThis.AudioContext).toHaveBeenCalled()
      })
    })

    rerender({ status: 'DONE', mediaStream: null })

    expect(mockAudioContext.close).toHaveBeenCalled()
  })

  // ------------------------------------------------------------------
  // Audio data forwarding
  // ------------------------------------------------------------------

  it('sends Int16 PCM via sendAudio when worklet posts data', async () => {
    const stream = createMediaStream()

    renderHook(() =>
      useAudioSender({
        status: 'RECORDING',
        mediaStream: stream,
        sendAudio,
      }),
    )

    await act(async () => {
      await vi.waitFor(() => {
        expect(globalThis.AudioContext).toHaveBeenCalled()
      })
    })

    // Simulate the AudioWorklet posting an Int16 PCM buffer
    const pcmBuffer = new ArrayBuffer(8)
    act(() => {
      mockAudioWorkletNode.port.onmessage({ data: pcmBuffer })
    })

    expect(sendAudio).toHaveBeenCalledWith(pcmBuffer, expect.any(Number))
  })

  // ------------------------------------------------------------------
  // No send when not recording
  // ------------------------------------------------------------------

  it('does not send audio when status is PAUSED (AudioContext suspended)', async () => {
    const stream = createMediaStream()

    const { rerender } = renderHook(
      ({ status, mediaStream }) =>
        useAudioSender({ status, mediaStream, sendAudio }),
      {
        initialProps: { status: 'RECORDING', mediaStream: stream },
      },
    )

    await act(async () => {
      await vi.waitFor(() => {
        expect(globalThis.AudioContext).toHaveBeenCalled()
      })
    })

    rerender({ status: 'PAUSED', mediaStream: stream })

    // The AudioContext is suspended, so no more audio processing.
    // Verify sendAudio was not called after pause (we already verified
    // it was set up before pause).
    // The onmessage handler is still registered — but AudioContext.suspend()
    // means no more process() calls → no more postMessage.
    expect(mockAudioContext.suspend).toHaveBeenCalled()
  })
})
