import { execFileSync } from 'node:child_process'
import { join } from 'node:path'

/**
 * Build the e2e stack from the current source, and start it.
 *
 * It returns when the stack serves the API. A stack that is already up is
 * built again only where the source changed.
 *
 * @throws {Error} When the stack does not build or does not become healthy.
 */
export default function globalSetup(): void {
  execFileSync(
    'docker',
    [
      'compose',
      '--file',
      join(import.meta.dirname, 'docker-compose.yml'),
      'up',
      '--detach',
      '--build',
      '--quiet-build',
      '--quiet-pull',
      '--wait',
    ],
    { stdio: ['ignore', process.stderr, process.stderr] },
  )
}
