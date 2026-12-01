/**
 * Fail when a tracked file that is not markdown names an `AGENTS.md`.
 *
 * Such a name is a pointer from a message to text that moves. Each line that
 * has one is printed.
 *
 * Usage: node agents-references.ts
 */
import { spawnSync } from 'node:child_process'
import { basename, resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')

const NO_MATCH = 1

main()

function main() {
  const result = spawnSync(
    'git',
    [
      'grep',
      '--line-number',
      '-I',
      '--fixed-strings',
      'AGENTS.md',
      '--',
      ':!*.md',
      `:!scripts/${basename(import.meta.filename)}`,
    ],
    { cwd: ROOT, encoding: 'utf8' },
  )
  if (result.error) throw result.error
  if (result.status === NO_MATCH) return
  if (result.status !== 0) {
    throw new Error(`git grep failed: ${result.stderr}`)
  }
  console.error(result.stdout.trimEnd())
  console.error(
    'Say how to fix the problem in the message itself, and remove the ' +
      'pointer to AGENTS.md.',
  )
  process.exit(1)
}
