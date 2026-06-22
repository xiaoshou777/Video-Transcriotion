import { useState, useRef, useEffect } from 'react'

/**
 * TranscriptionItem — a single transcription segment row.
 *
 * Displays clean flowing text (no per-line timestamps). When editable,
 * shows edit ✏️ and delete 🗑 icons. Clicking edit switches to an inline input.
 *
 * Props:
 *   segment   — { id, startTime, text, ... }
 *   onEdit    — (id, newText) => void
 *   onDelete  — (id) => void
 *   editable  — boolean, controls whether edit/delete icons appear
 */
export default function TranscriptionItem({
  segment,
  onEdit,
  onDelete,
  editable = false,
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(segment.text)
  const inputRef = useRef(null)

  useEffect(() => {
    if (editing && inputRef.current) {
      inputRef.current.focus()
      // Move cursor to end
      inputRef.current.setSelectionRange(draft.length, draft.length)
    }
  }, [editing]) // eslint-disable-line react-hooks/exhaustive-deps

  const confirm = () => {
    const trimmed = draft.trim()
    if (trimmed && trimmed !== segment.text) {
      onEdit(segment.id, trimmed)
    }
    setEditing(false)
    setDraft(trimmed || segment.text)
  }

  const cancel = () => {
    setDraft(segment.text)
    setEditing(false)
  }

  return (
    <div className="group flex items-start gap-2 py-2 px-1 border-b border-gray-100">
      {/* Text / Edit input */}
      {editing ? (
        <input
          ref={inputRef}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') confirm()
            if (e.key === 'Escape') cancel()
          }}
          className="flex-1 border border-blue-300 rounded px-2 py-1 text-sm
                     focus:outline-none focus:ring-1 focus:ring-blue-400"
        />
      ) : (
        <span className="flex-1 text-sm text-gray-800">{segment.text}</span>
      )}

      {/* Action icons (only when editable and NOT editing) */}
      {editable && !editing && (
        <div className="flex items-center gap-1 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
          <button
            onClick={() => {
              setDraft(segment.text)
              setEditing(true)
            }}
            className="text-gray-400 hover:text-blue-500 text-sm px-1"
            title="编辑"
            aria-label="编辑"
          >
            ✏️
          </button>
          <button
            onClick={() => onDelete(segment.id)}
            className="text-gray-400 hover:text-red-500 text-sm px-1"
            title="删除"
            aria-label="删除"
          >
            🗑
          </button>
        </div>
      )}
    </div>
  )
}
