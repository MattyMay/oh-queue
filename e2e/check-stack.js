/**
 * Stop the e2e run with a clear message when the stack is not up, instead of
 * letting each Playwright test time out on its own navigation.
 *
 * It asks for health/db through the frontend's own dev proxy, so one request
 * covers the frontend, the backend, and Postgres.
 */
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:5173'
const healthURL = new URL('/api/v1/health/db', baseURL)

const response = await fetch(healthURL).catch(
  (/** @type {unknown} */ error) => {
    if (!(error instanceof TypeError)) {
      throw error
    }

    stop(
      `Nothing answered at ${healthURL.href} (${reason(error.cause)}).\n` +
        'Start the stack first, from the repo root: docker compose up',
    )
  },
)

if (!response.ok) {
  stop(
    `${healthURL.href} answered ${response.status}: ${await response.text()}\n` +
      'The stack is up, but not healthy. Look at its logs, from the repo root: docker compose logs',
  )
}

/**
 * Print a message and end the process with a failure.
 *
 * @param {string} message What went wrong, and what to do.
 * @returns {never}
 */
function stop(message) {
  console.error(message)
  process.exit(1)
}

/**
 * Say why a request reached nothing, from the cause `fetch` gives.
 *
 * @param {unknown} cause The `cause` of the `TypeError` that `fetch` threw.
 * @returns {string} The messages of the underlying errors.
 */
function reason(cause) {
  if (cause instanceof AggregateError) {
    return cause.errors
      .map((/** @type {unknown} */ each) => String(each))
      .join('; ')
  }

  return String(cause)
}
