import { useState, useEffect } from 'react'

/**
 * BrowserCheck — detects whether the current browser supports the
 * screen-capture APIs required by the app.
 *
 * Performs pure feature detection (no User-Agent parsing):
 *   1. navigator.mediaDevices exists
 *   2. navigator.mediaDevices.getDisplayMedia is a function
 *
 * When either check fails a friendly Chinese-language warning is shown.
 * Otherwise the children are rendered normally.
 */
export default function BrowserCheck({ children }) {
  const [compatible, setCompatible] = useState(null) // null = checking

  useEffect(() => {
    const ok =
      typeof navigator !== 'undefined' &&
      navigator.mediaDevices != null &&
      typeof navigator.mediaDevices.getDisplayMedia === 'function'
    setCompatible(ok)
  }, [])

  // Still checking — show nothing (renders in a frame, user won't notice)
  if (compatible === null) return null

  if (!compatible) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-gray-100 p-8">
        <div className="max-w-md bg-white rounded-xl shadow-lg p-8 text-center">
          <div className="text-4xl mb-4">⚠️</div>
          <h1 className="text-xl font-bold text-gray-800 mb-3">
            浏览器不兼容
          </h1>
          <p className="text-gray-600 leading-relaxed">
            当前浏览器不支持屏幕分享功能，请使用 Chrome 或 Edge 浏览器。
          </p>
        </div>
      </div>
    )
  }

  return children
}
