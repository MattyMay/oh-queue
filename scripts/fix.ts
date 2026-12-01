/**
 * Run every `fix:<package>` script in the root package.json, in order.
 *
 * Each script runs, even after another fails. The command fails when any
 * script fails, and names each one that did.
 *
 * Usage:
 *   node scripts/fix.ts
 */
import { spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')

main()

function main() {
  const failed = fixScripts().filter((name) => !run(name))
  if (failed.length > 0) {
    console.error(`\nThese fixes failed: ${failed.join(', ')}.`)
    console.error(
      'Fix what they report by hand. Run one again with `npm run <name>`.',
    )
    process.exit(1)
  }
}

/** Return the name of each `fix:<package>` script in the root package.json. */
function fixScripts(): string[] {
  const manifest = JSON.parse(
    readFileSync(resolve(ROOT, 'package.json'), 'utf8'),
  ) as { scripts: Record<string, string> }
  return Object.keys(manifest.scripts).filter((name) => name.startsWith('fix:'))
}

/**
 * Run one npm script from the repo root, with its output shown.
 *
 * @param name - The script's name.
 * @returns Whether the script succeeded.
 */
function run(name: string): boolean {
  console.log(`\n> npm run ${name}`)
  const result = spawnSync('npm', ['run', '--silent', name], {
    cwd: ROOT,
    stdio: 'inherit',
  })
  if (result.error) throw result.error
  return result.status === 0
}
