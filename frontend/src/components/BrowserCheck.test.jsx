import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import BrowserCheck from './BrowserCheck'

const originalNavigator = globalThis.navigator

describe('BrowserCheck', () => {
  beforeEach(() => {
    // Reset navigator before each test
    globalThis.navigator = originalNavigator
  })

  afterEach(() => {
    globalThis.navigator = originalNavigator
  })

  it('renders children when browser is compatible', () => {
    // Mock a fully compatible browser
    Object.defineProperty(globalThis, 'navigator', {
      value: {
        mediaDevices: {
          getDisplayMedia: () => {},
        },
      },
      writable: true,
      configurable: true,
    })

    render(
      <BrowserCheck>
        <div data-testid="child">App Content</div>
      </BrowserCheck>,
    )

    expect(screen.getByTestId('child')).toBeInTheDocument()
    expect(screen.getByText('App Content')).toBeInTheDocument()
  })

  it('shows warning when getDisplayMedia is missing (mediaDevices exists but no method)', () => {
    Object.defineProperty(globalThis, 'navigator', {
      value: {
        mediaDevices: {},
      },
      writable: true,
      configurable: true,
    })

    render(
      <BrowserCheck>
        <div>Should not render</div>
      </BrowserCheck>,
    )

    expect(screen.getByText(/浏览器不兼容/)).toBeInTheDocument()
    expect(
      screen.getByText(/请使用 Chrome 或 Edge 浏览器/),
    ).toBeInTheDocument()
  })

  it('shows warning when mediaDevices is completely missing', () => {
    Object.defineProperty(globalThis, 'navigator', {
      value: {},
      writable: true,
      configurable: true,
    })

    render(
      <BrowserCheck>
        <div>Should not render</div>
      </BrowserCheck>,
    )

    expect(screen.getByText(/浏览器不兼容/)).toBeInTheDocument()
  })
})
