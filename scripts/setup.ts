#!/usr/bin/env node
/**
 * Set up a fresh clone for development.
 *
 * It checks the tools the repo needs, writes each `.env` that is missing, installs
 * the check runner and each package's dependencies, downloads the Playwright browsers, and builds
 * the dev images. The `presetup` script in the root package.json checks the
 * Node.js version first, because an older Node.js cannot run this file. Each step stops the run when it fails. Running it again is
 * safe: it keeps every existing `.env` and installs from the lockfiles again.
 *
 * Usage: npm run setup
 */
import { execFileSync, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync } from 'node:fs'
import { join, resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')

const ENV_DIRS = ['.', 'apps/backend']

main()

function main() {
  checkTools()

  step('Environment', () => ENV_DIRS.forEach(writeEnv))
  step('Check runner', () => run('npm', ['ci'], '.'))
  step('Backend dependencies', () => run('uv', ['sync'], 'apps/backend'))
  step('Frontend dependencies', () => run('npm', ['ci'], 'apps/frontend'))
  step('End-to-end dependencies', () => run('npm', ['ci'], 'e2e'))
  step('Repo tooling dependencies', () => run('npm', ['ci'], 'scripts'))
  step('Example photo source dependencies', () =>
    run('uv', ['sync'], 'examples/photo-source'),
  )
  step(
    'Playwright browsers (may ask for sudo, to install system libraries)',
    () => run('npm', ['run', 'install-browsers'], 'e2e'),
  )
  step('Dev images', () => run('docker', ['compose', 'build'], '.'))

  console.log(`
Done. Next:
  docker compose up    start the stack: http://localhost:5173
  npm run check        run every check (needs the stack running)`)
}

/** Stop the run, naming every missing tool, when a tool the repo needs is absent. */
function checkTools() {
  const problems: string[] = []

  if (!answers('uv', ['--version'])) {
    problems.push('uv: https://docs.astral.sh/uv/getting-started/installation/')
  }

  if (!answers('docker', ['compose', 'version'])) {
    problems.push('Docker with Compose: https://docs.docker.com/get-docker/')
  }

  if (problems.length > 0) {
    console.error(
      `Install these first:\n${problems.map((problem) => `  - ${problem}`).join('\n')}`,
    )
    process.exit(1)
  }
}

/**
 * Tell if a command runs and exits 0.
 *
 * @param command The program to run.
 * @param args Its arguments.
 * @returns `false` when the program is not installed or fails.
 */
function answers(command: string, args: string[]): boolean {
  const result = spawnSync(command, args, { stdio: 'ignore' })

  return result.error === undefined && result.status === 0
}

/**
 * Print a heading, then do one step.
 *
 * @param title What the step sets up.
 * @param action The work. It throws to stop the run.
 */
function step(title: string, action: () => void) {
  console.log(`\n==> ${title}`)
  action()
}

/**
 * Copy a directory's `.env.example` to `.env`, unless `.env` is already there.
 *
 * @param dir The directory, relative to the repo root.
 */
function writeEnv(dir: string) {
  const env = resolve(ROOT, dir, '.env')
  const shown = join(dir, '.env')

  if (existsSync(env)) {
    console.log(`${shown} is already there. Kept it.`)
    return
  }

  copyFileSync(resolve(ROOT, dir, '.env.example'), env)
  console.log(`Wrote ${shown} from ${join(dir, '.env.example')}.`)
}

/**
 * Run a command in a directory of the repo, with its output on the screen.
 *
 * @param command The program to run.
 * @param args Its arguments.
 * @param dir The directory, relative to the repo root.
 * @throws When the command fails.
 */
function run(command: string, args: string[], dir: string) {
  execFileSync(command, args, { cwd: resolve(ROOT, dir), stdio: 'inherit' })
}
