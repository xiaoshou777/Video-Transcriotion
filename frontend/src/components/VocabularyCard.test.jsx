import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import VocabularyCard from './VocabularyCard'

describe('VocabularyCard', () => {
  const defaultProps = {
    word: 'ubiquitous',
    translation: '无处不在的',
    example: 'Smartphones have become ubiquitous in modern society.',
  }

  it('renders word and translation', () => {
    render(<VocabularyCard {...defaultProps} />)

    expect(screen.getByText('ubiquitous')).toBeInTheDocument()
    expect(screen.getByText('无处不在的')).toBeInTheDocument()
  })

  it('renders reading when provided', () => {
    render(
      <VocabularyCard
        {...defaultProps}
        word="勉強"
        reading="べんきょう"
        translation="学习"
      />,
    )

    expect(screen.getByText('べんきょう')).toBeInTheDocument()
  })

  it('does not render reading when not provided', () => {
    render(<VocabularyCard {...defaultProps} />)

    // The example is hidden by default, reading element is absent
    expect(screen.queryByTestId('reading')).toBeNull()
  })

  it('example is hidden by default', () => {
    render(<VocabularyCard {...defaultProps} />)

    expect(
      screen.queryByText(/Smartphones have become ubiquitous/),
    ).not.toBeInTheDocument()
  })

  it('example appears on click and hides on second click', () => {
    render(<VocabularyCard {...defaultProps} />)

    const card = screen.getByRole('button')
    fireEvent.click(card)

    expect(
      screen.getByText(/Smartphones have become ubiquitous/),
    ).toBeInTheDocument()

    fireEvent.click(card)

    expect(
      screen.queryByText(/Smartphones have become ubiquitous/),
    ).not.toBeInTheDocument()
  })

  it('example has quote formatting with book emoji', () => {
    render(<VocabularyCard {...defaultProps} />)

    fireEvent.click(screen.getByRole('button'))

    const exampleEl = screen.getByText(/Smartphones/)
    expect(exampleEl.className).toContain('italic')
    expect(screen.getByText('📖')).toBeInTheDocument()
  })
})
