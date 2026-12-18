#!/usr/bin/env node
/**
 * Set up a clone for development.
 *
 * It checks the tools the repo needs, writes `.env` when it is missing,
 * installs the check runner and each package's dependencies, downloads the
 * Playwright browsers, and builds the dev images. When `.env` is already there,
 * it adds to its end each setting from `.env.example` that it does not name.
 * The last lines of the output name those settings, also when a step fails.
 * The `presetup` script in the root package.json checks the Node.js version
 * first, because an older Node.js cannot run this file.
 *
 * Each step stops the run when it fails. The script is idempotent: two runs
 * give the same result as one run. It never changes a line of an existing
 * `.env`, and installs from the lockfiles again. The one exception is the
 * system libraries that the Playwright browsers need: a second run can upgrade
 * them.
 *
 * Usage: npm run setup
 */
import { execFileSync, spawnSync } from 'node:child_process'
import {
  appendFileSync,
  constants,
  copyFileSync,
  existsSync,
  readFileSync,
} from 'node:fs'
import { resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')

main()

function main() {
  checkTools()

  let added: string[] = []

  try {
    step('Environment', () => {
      added = writeEnv()
    })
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
  } finally {
    reportAddedSettings(added)
  }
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
 * Write `.env` at the repo root from `.env.example`.
 *
 * A missing `.env` becomes a copy of `.env.example`. An existing `.env` gets
 * the settings that it lacks.
 *
 * @returns The names of the settings added to an existing `.env`.
 */
function writeEnv(): string[] {
  const env = resolve(ROOT, '.env')
  const example = resolve(ROOT, '.env.example')

  if (!existsSync(env)) {
    copyFileSync(example, env, constants.COPYFILE_EXCL)
    console.log('Wrote .env from .env.example.')
    return []
  }

  return addMissingSettings(env, example)
}

/**
 * Add to the end of an env file each setting of an example that it does not
 * name.
 *
 * Each added setting comes with the comments of its group in the example. The
 * file only gets text at its end, in one write, so no line of it changes. A
 * setting that the file names in any form, also commented out, is not added.
 *
 * @param env The path of the env file.
 * @param example The path of the example.
 * @returns The names of the added settings, in the order of the example.
 */
function addMissingSettings(env: string, example: string): string[] {
  const content = readFileSync(env)
  const named = new Set(namedSettings(content.toString('utf8')))
  const added: string[] = []
  const groups = settingGroups(readFileSync(example, 'utf8')).flatMap(
    ({ comments, settings }) => {
      const missing = settings.filter(({ name }) => !named.has(name))
      added.push(...missing.map(({ name }) => name))

      return missing.length === 0
        ? []
        : [[...comments, ...missing.map(({ line }) => line)].join('\n')]
    },
  )

  if (added.length === 0) {
    console.log('.env is already there, with every setting. Kept it.')
    return added
  }

  const separator =
    content.length === 0 ? '' : content.at(-1) === 0x0a ? '\n' : '\n\n'
  appendFileSync(env, `${separator}${groups.join('\n\n')}\n`)
  console.log(
    `.env is already there. Kept it, and added ${added.length} settings to its end.`,
  )

  return added
}

/**
 * Read the names of the settings that an env file names in any form.
 *
 * @param content The text of the env file.
 * @returns The name of each line of the form `NAME=value`, also with
 *   `export` before it, or commented out.
 */
function namedSettings(content: string): string[] {
  return content
    .split('\n')
    .map(
      (line) =>
        /^\s*(?:#\s*)?(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=/.exec(
          line,
        )?.[1],
    )
    .filter((name) => name !== undefined)
}

/**
 * Split an example env file into groups: runs of lines between blank lines.
 *
 * @param content The text of the example.
 * @returns For each group, its comment lines and its settings, in file order.
 */
function settingGroups(
  content: string,
): { comments: string[]; settings: { name: string; line: string }[] }[] {
  return content.split(/\n\s*\n/).map((group) => {
    const lines = group.split('\n').filter((line) => line.trim() !== '')

    return {
      comments: lines.filter((line) => line.trimStart().startsWith('#')),
      settings: lines.flatMap((line) => {
        const name = /^([A-Za-z_][A-Za-z0-9_]*)=/.exec(line)?.[1]

        return name === undefined ? [] : [{ name, line }]
      }),
    }
  })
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

/**
 * Name the settings that the run added to `.env`, when there are any.
 *
 * @param added The names of the settings.
 */
function reportAddedSettings(added: string[]) {
  if (added.length === 0) {
    return
  }

  console.warn(`
New settings: .env did not have these, so they are now at its end, with the
values from .env.example. Check them:
${added.map((name) => `  - ${name}`).join('\n')}`)
}
