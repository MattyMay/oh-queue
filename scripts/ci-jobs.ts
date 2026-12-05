/**
 * Fail when a package's checks have no job in CI.
 *
 * A package's checks are a `check:<package>` script in the root
 * `package.json`. CI runs them in a job whose step is
 * `npm run check:<package>`. Each package installs different tools, so each
 * job is written by hand. Each script without such a step is printed.
 *
 * Usage: node ci-jobs.ts
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')
const WORKFLOW = '.github/workflows/ci.yml'

main()

function main() {
  const inCi = scriptsRunInCi()
  const missing = packageScripts().filter((script) => !inCi.has(script))
  if (missing.length === 0) return
  for (const script of missing) console.error(script)
  console.error(
    `Add a job to ${WORKFLOW} for each script above. The job installs what ` +
      'the package needs, then runs `npm run <script>`.',
  )
  process.exit(1)
}

/** The root `package.json` scripts that run one package's checks. */
function packageScripts(): string[] {
  const manifest = JSON.parse(
    readFileSync(resolve(ROOT, 'package.json'), 'utf8'),
  ) as { scripts: Record<string, string> }
  return Object.keys(manifest.scripts).filter((name) =>
    name.startsWith('check:'),
  )
}

/** The `check:*` scripts that a step of the CI workflow runs. */
function scriptsRunInCi(): Set<string> {
  const workflow = readFileSync(resolve(ROOT, WORKFLOW), 'utf8')
  return new Set(
    Array.from(
      workflow.matchAll(/(?<=^\s*(?:-\s+)?run:\s+npm run )check:\S+(?=\s*$)/gm),
      (match) => match[0],
    ),
  )
}
