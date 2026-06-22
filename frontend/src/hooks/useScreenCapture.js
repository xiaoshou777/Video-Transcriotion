import { useState, useCallback, useRef } from 'react'

/**
 * useScreenCapture — manages getDisplayMedia for screen + system audio capture.
 *
 * Provides startCapture / stopCapture, the active mediaStream for video
 * preview, and error / warning states for user feedback.
 */
export default function useScreenCapture() {
  const [mediaStream, setMediaStream] = useState(null)
  const [error, setError] = useState(null)
  const [warning, setWarning] = useState(null)

  // Keep a ref so we can stop tracks even if the stream gets replaced
  const streamRef = useRef(null)

  /** Request screen share from the user. */
  const startCapture = useCallback(async () => {
    setError(null)
    setWarning(null)

    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({
        video: true,
        audio: true,
      })

      // Check that an audio track was actually shared
      const audioTracks = stream.getAudioTracks()
      if (audioTracks.length === 0) {
        setWarning('未检测到系统音频，请确认勾选了「分享系统音频」')
      }

      // Clean up the previous stream if any
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
      }

      streamRef.current = stream
      setMediaStream(stream)
      return stream
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        // User cancelled the picker — not an error
        return null
      }

      if (err instanceof DOMException && err.name === 'NotSupportedError') {
        setError('当前浏览器不支持屏幕分享功能，请使用 Chrome 或 Edge 浏览器')
      } else {
        setError('无法获取屏幕权限，请检查浏览器设置')
      }

      console.error('[useScreenCapture] startCapture failed:', err)
      return null
    }
  }, [])

  /** Stop all media tracks and release the stream. */
  const stopCapture = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }
    setMediaStream(null)
    setWarning(null)
    setError(null)
  }, [])

  return {
    mediaStream,
    error,
    warning,
    startCapture,
    stopCapture,
  }
}
