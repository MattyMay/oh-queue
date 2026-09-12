import type { SystemScheme } from '../useTheme'

/** A system color scheme that a test sets. */
export class FakeSystemScheme extends EventTarget implements SystemScheme {
  matches: boolean

  /** @param dark Whether the system starts out dark. */
  constructor(dark = false) {
    super()
    this.matches = dark
  }

  /** Change the system scheme, as a user would in the system settings. */
  set(dark: boolean): void {
    this.matches = dark
    this.dispatchEvent(new Event('change'))
  }
}
