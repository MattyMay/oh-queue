/**
 * Check or fix the format of every markdown file that git tracks.
 *
 * Prettier wraps the prose at 80 columns, and takes its other options from
 * the nearest config. Vendored files keep the format of their upstream.
 *
 * Usage:
 *   node markdown.ts --check    # fail when a file is not formatted
 *   node markdown.ts --write    # format each file
 */
import { execFileSync, spawnSync } from 'node:child_process'
import { resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')

const PRETTIER_OPTIONS = ['--prose-wrap', 'always', '--print-width', '80']

main()

function main() {
  const mode = process.argv[2]
  if (mode !== '--check' && mode !== '--write') {
    console.error('Usage: node markdown.ts --check | --write')
    process.exit(2)
  }
  const result = spawnSync(
    'prettier',
    [mode, ...PRETTIER_OPTIONS, ...trackedMarkdown()],
    { cwd: ROOT, stdio: 'inherit' },
  )
  if (result.error) throw result.error
  if (result.status !== 0 && mode === '--check') {
    console.error('Run `npm run fix` from the repo root to format them.')
  }
  process.exit(result.status ?? 1)
}

/** Return the path of each tracked markdown file, from the repo root. */
function trackedMarkdown(): string[] {
  const listed = execFileSync(
    'git',
    ['ls-files', '-z', '--', '*.md', ':!:**/vendor/**'],
    { cwd: ROOT, encoding: 'utf8' },
  )
  return listed.split('\0').filter((path) => path !== '')
}
