import { describe, it, expect } from 'vitest'

import { createTheme } from '../useTheme'
import { FakeSystemScheme } from './FakeSystemScheme'
import { MemoryStorage } from './MemoryStorage'

function storageWith(theme: string): MemoryStorage {
  const storage = new MemoryStorage()
  storage.setItem('theme', theme)

  return storage
}

describe('createTheme', () => {
  it('follows the system when no choice is remembered', () => {
    const root = document.createElement('html')

    const theme = createTheme(
      new MemoryStorage(),
      root,
      new FakeSystemScheme(true),
    )

    expect(theme.dark.value).toBe(true)
    expect(root.hasAttribute('data-theme')).toBe(false)
  })

  it('follows a change to the system', () => {
    const system = new FakeSystemScheme(false)

    const theme = createTheme(
      new MemoryStorage(),
      document.createElement('html'),
      system,
    )

    system.set(true)

    expect(theme.dark.value).toBe(true)
  })

  it('applies a remembered choice at once, over the system', () => {
    const root = document.createElement('html')

    const theme = createTheme(
      storageWith('dark'),
      root,
      new FakeSystemScheme(false),
    )

    expect(theme.dark.value).toBe(true)
    expect(root.getAttribute('data-theme')).toBe('dark')
  })

  it('follows the system when the remembered choice is unknown', () => {
    const root = document.createElement('html')

    const theme = createTheme(
      storageWith('purple'),
      root,
      new FakeSystemScheme(true),
    )

    expect(theme.dark.value).toBe(true)
    expect(root.hasAttribute('data-theme')).toBe(false)
  })

  it('applies and remembers a choice that differs from the system', () => {
    const storage = new MemoryStorage()
    const root = document.createElement('html')
    const system = new FakeSystemScheme(false)
    const theme = createTheme(storage, root, system)

    theme.dark.value = true
    system.set(true)
    system.set(false)

    expect(theme.dark.value).toBe(true)
    expect(root.getAttribute('data-theme')).toBe('dark')
    expect(storage.getItem('theme')).toBe('dark')
  })

  it('follows the system again when the user sets it to match', () => {
    const storage = storageWith('dark')
    const root = document.createElement('html')
    const system = new FakeSystemScheme(false)
    const theme = createTheme(storage, root, system)

    theme.dark.value = false
    system.set(true)

    expect(theme.dark.value).toBe(true)
    expect(root.hasAttribute('data-theme')).toBe(false)
    expect(storage.getItem('theme')).toBeNull()
  })
})
