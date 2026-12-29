/** The shortest wait before a queue is read again, in milliseconds. */
const SOONEST = 1000

/**
 * The longest wait before a queue is read again, in milliseconds. A browser
 * timer of more than about 24 days fires at once.
 */
const LATEST = 60 * 60 * 1000

/**
 * Return how long to wait before a queue is read again, so that the page
 * shows when it opens or closes on its own. No signal tells of that change.
 *
 * @param changes When each queue on the page next opens or closes, or null
 * for never.
 * @returns The wait in milliseconds, or false when no change is ahead.
 */
export function untilNextChange(changes: (string | null)[]): number | false {
  const times = changes.flatMap((change) =>
    change === null ? [] : [Date.parse(change)],
  )

  if (times.length === 0) {
    return false
  }

  const wait = Math.min(...times) - Date.now()

  return Math.min(Math.max(wait, SOONEST), LATEST)
}

/**
 * Return the words for a time, in the reader's language and time zone.
 *
 * @param at The time, in ISO 8601.
 */
export function timeName(at: string): string {
  return new Date(at).toLocaleString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}
