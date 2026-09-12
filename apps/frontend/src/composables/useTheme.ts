import {
  computed,
  inject,
  ref,
  watch,
  type InjectionKey,
  type WritableComputedRef,
} from 'vue'

/** The color scheme of the app. */
export interface Theme {
  /**
   * Whether the app is dark. It follows the system until the user sets it.
   * A value that matches the system follows the system again.
   */
  dark: WritableComputedRef<boolean>
}

/** Whether the system prefers a dark color scheme, and when that changes. */
export interface SystemScheme {
  readonly matches: boolean
  addEventListener(type: 'change', listener: () => void): void
}

export const themeKey: InjectionKey<Theme> = Symbol('theme')

const STORAGE_KEY = 'theme'

type Choice = 'light' | 'dark'

/**
 * Make the theme of the app.
 *
 * It reads the choice that `storage` remembers, and applies it to `root` at
 * once. Each later choice is applied and remembered too.
 *
 * @param storage Where the choice is remembered, such as `localStorage`.
 * @param root The element that carries the `data-theme` attribute the CSS reads.
 * @param system Whether the system prefers dark, such as
 *   `matchMedia('(prefers-color-scheme: dark)')`.
 * @returns The theme, for `main.ts` to provide under `themeKey`.
 */
export function createTheme(
  storage: Storage,
  root: HTMLElement,
  system: SystemScheme,
): Theme {
  const choice = ref(readChoice(storage))
  const systemDark = ref(system.matches)

  system.addEventListener('change', () => {
    systemDark.value = system.matches
  })

  watch(choice, (value) => applyChoice(value, storage, root), {
    immediate: true,
    flush: 'sync',
  })

  const dark = computed({
    get: () =>
      (choice.value ?? (systemDark.value ? 'dark' : 'light')) === 'dark',
    set: (value) => {
      choice.value =
        value === systemDark.value ? null : value ? 'dark' : 'light'
    },
  })

  return { dark }
}

function readChoice(storage: Storage): Choice | null {
  const stored = storage.getItem(STORAGE_KEY)

  return stored === 'light' || stored === 'dark' ? stored : null
}

function applyChoice(
  value: Choice | null,
  storage: Storage,
  root: HTMLElement,
): void {
  if (value === null) {
    root.removeAttribute('data-theme')
    storage.removeItem(STORAGE_KEY)

    return
  }

  root.dataset.theme = value
  storage.setItem(STORAGE_KEY, value)
}

/**
 * Read the theme that `main.ts` provides.
 *
 * @throws {Error} When no component above provides a theme.
 */
export function useTheme(): Theme {
  const theme = inject(themeKey)

  if (theme === undefined) {
    throw new Error('No theme. Provide one under themeKey.')
  }

  return theme
}
