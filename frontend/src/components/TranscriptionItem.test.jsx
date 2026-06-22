import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import TranscriptionItem from './TranscriptionItem'

const defaultSegment = {
  id: 'seg_001',
  startTime: '00:01:23.500',
  endTime: '00:01:26.200',
  text: 'This is an example sentence.',
}

describe('TranscriptionItem', () => {
  it('renders text content', () => {
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
      />,
    )

    // Text is displayed (no per-line timestamp — clean continuous prose)
    expect(
      screen.getByText('This is an example sentence.'),
    ).toBeInTheDocument()
    // Timestamp is no longer rendered per-line
    expect(screen.queryByText('[00:01:23.500]')).not.toBeInTheDocument()
  })

  it('edit icon not shown when not editable', () => {
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        editable={false}
      />,
    )

    expect(screen.queryByLabelText('编辑')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('删除')).not.toBeInTheDocument()
  })

  it('edit and delete icons shown when editable', () => {
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        editable={true}
      />,
    )

    expect(screen.getByLabelText('编辑')).toBeInTheDocument()
    expect(screen.getByLabelText('删除')).toBeInTheDocument()
  })

  it('clicking edit enters edit mode with initial text', () => {
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        editable={true}
      />,
    )

    fireEvent.click(screen.getByLabelText('编辑'))

    const input = screen.getByRole('textbox')
    expect(input).toBeInTheDocument()
    expect(input.value).toBe('This is an example sentence.')
  })

  it('confirming edit calls onEdit with correct args', () => {
    const onEdit = vi.fn()
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={onEdit}
        onDelete={vi.fn()}
        editable={true}
      />,
    )

    // Enter edit mode
    fireEvent.click(screen.getByLabelText('编辑'))
    // Change text
    const input = screen.getByRole('textbox')
    fireEvent.change(input, { target: { value: 'Edited text.' } })
    // Press Enter to confirm
    fireEvent.keyDown(input, { key: 'Enter' })

    expect(onEdit).toHaveBeenCalledWith('seg_001', 'Edited text.')
    // Should exit edit mode
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('cancelling edit restores original text', () => {
    const onEdit = vi.fn()
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={onEdit}
        onDelete={vi.fn()}
        editable={true}
      />,
    )

    // Enter edit mode
    fireEvent.click(screen.getByLabelText('编辑'))
    // Change text
    const input = screen.getByRole('textbox')
    fireEvent.change(input, { target: { value: 'Changed.' } })
    // Press Escape to cancel
    fireEvent.keyDown(input, { key: 'Escape' })

    expect(onEdit).not.toHaveBeenCalled()
    // Original text should be displayed
    expect(
      screen.getByText('This is an example sentence.'),
    ).toBeInTheDocument()
  })

  it('delete calls onDelete with segment id', () => {
    const onDelete = vi.fn()
    render(
      <TranscriptionItem
        segment={defaultSegment}
        onEdit={vi.fn()}
        onDelete={onDelete}
        editable={true}
      />,
    )

    fireEvent.click(screen.getByLabelText('删除'))

    expect(onDelete).toHaveBeenCalledWith('seg_001')
  })
})
