/**
 * Fail when the generated API client does not match `openapi.json`.
 *
 * It generates a second copy beside the committed one, so the mutator import
 * resolves the same way, then compares the two.
 *
 * Usage: node scripts/check-client.ts
 */
import { execFileSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'

const COMMITTED = 'src/api/generated'

const FRESH = 'src/api/.generated-check'

const WRITE = 'npm run generate, from the repo root'

main()

function main(): void {
  rmSync(FRESH, { recursive: true, force: true })

  try {
    execFileSync('npx', ['orval'], {
      env: { ...process.env, ORVAL_OUTPUT_DIR: FRESH },
      stdio: ['ignore', 'ignore', 'inherit'],
    })

    if (!sameTree(COMMITTED, FRESH)) {
      console.error(`${COMMITTED} is out of date. Update it with: ${WRITE}`)
      process.exitCode = 1
    }
  } finally {
    rmSync(FRESH, { recursive: true, force: true })
  }
}

/** Tell if two directories hold the same files with the same contents. */
function sameTree(left: string, right: string): boolean {
  const leftFiles = listFiles(left)
  const rightFiles = listFiles(right)

  if (leftFiles.join('\n') !== rightFiles.join('\n')) {
    return false
  }

  return leftFiles.every(
    (file) =>
      readFileSync(join(left, file), 'utf8') ===
      readFileSync(join(right, file), 'utf8'),
  )
}

/** List every file under a directory, relative to it, sorted. A missing directory is empty. */
function listFiles(dir: string): string[] {
  if (!existsSync(dir)) {
    return []
  }

  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name).slice(dir.length + 1))
    .sort()
}
