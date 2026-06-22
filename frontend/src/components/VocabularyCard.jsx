import { useState } from 'react'

/**
 * VocabularyCard — displays a single vocabulary word card.
 *
 * Default (collapsed): shows word (+ reading for Japanese) + translation.
 * Expanded (click): also shows the example sentence.
 *
 * Props:
 *   word        — the vocabulary word
 *   translation — Chinese translation
 *   example     — example sentence from the transcript
 *   reading     — hiragana reading (Japanese only, optional)
 */
export default function VocabularyCard({ word, translation, example, reading }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div
      onClick={() => setExpanded((v) => !v)}
      className="bg-white border border-gray-200 rounded-lg p-4 shadow-sm
                 cursor-pointer hover:shadow-md hover:border-blue-300
                 transition-all duration-200 select-none"
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          setExpanded((v) => !v)
        }
      }}
    >
      {/* Word */}
      <div className="font-bold text-lg text-gray-900">{word}</div>

      {/* Reading (Japanese only) */}
      {reading && (
        <div className="text-sm text-gray-400 mt-0.5">{reading}</div>
      )}

      {/* Translation */}
      <div className="text-gray-600 mt-1">{translation}</div>

      {/* Example (expandable) */}
      {expanded && (
        <div className="mt-3 pt-3 border-t border-gray-100">
          <span className="text-gray-400 text-sm">📖 </span>
          <span className="text-gray-500 italic">
            &ldquo;{example}&rdquo;
          </span>
        </div>
      )}
    </div>
  )
}
