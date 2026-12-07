/**
 * How long the answer to a query stays fresh, in milliseconds.
 *
 * Vue Query does not read a fresh answer again when the tab is shown again,
 * or when another component that uses the query mounts. An invalidation
 * reads it again at once.
 */
export const STALE_TIME = 10_000
