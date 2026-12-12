/**
 * Fail when a compose file outside production publishes a port to the
 * network.
 *
 * Docker publishes a port with firewall rules of its own, which a host
 * firewall such as ufw does not see. A port with no host address is open on
 * every interface of the machine. The development and test stacks run a
 * debugger and sign anyone in with a cookie, so such a port lets anyone on
 * the network run code or act as any user.
 *
 * Each compose file that git tracks is read, except a production file: one
 * whose name has `.prod.` in it. Each entry under `ports:` must bind to a
 * loopback address, such as `127.0.0.1:8000:8000`. Each entry that does
 * not is printed, with its file and line.
 *
 * The files are read line by line, not parsed as YAML: `scripts/` uses only
 * Node's built-in modules. An entry in the long syntax must name its
 * `host_ip` on a line of its own.
 *
 * Usage: node compose-ports.ts
 */
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const ROOT = resolve(import.meta.dirname, '..')

const LOOPBACK = /^(?:127(?:\.\d{1,3}){3}|\[::1\])$/

type Entry = { file: string; line: number; text: string; hostIp: string }

main()

function main() {
  const open = composeFiles()
    .flatMap(portEntries)
    .filter((entry) => !LOOPBACK.test(entry.hostIp))
  if (open.length === 0) return
  for (const entry of open) {
    console.error(`${entry.file}:${entry.line}: ${entry.text}`)
  }
  console.error(
    'Each port above is open to the network. Bind it to loopback: write ' +
      '"127.0.0.1:<host port>:<container port>", or in the long syntax, ' +
      'add "host_ip: 127.0.0.1". A file that must publish to the network ' +
      'is a production file: put ".prod." in its name.',
  )
  process.exit(1)
}

/** The compose files that git tracks, outside production. */
function composeFiles(): string[] {
  const tracked = execFileSync(
    'git',
    ['ls-files', '*compose*.yml', '*compose*.yaml'],
    { cwd: ROOT, encoding: 'utf8' },
  )
  return tracked
    .split('\n')
    .filter((file) => file !== '' && !file.includes('.prod.'))
}

/** Each entry under a `ports:` key of a compose file, with its host address. */
function portEntries(file: string): Entry[] {
  const lines = readFileSync(resolve(ROOT, file), 'utf8').split('\n')
  const entries: Entry[] = []
  lines.forEach((line, index) => {
    const ports = /^(\s*)ports:\s*(.*?)\s*$/.exec(line)
    if (ports === null) return
    const inline = ports[2] ?? ''
    if (inline === '') {
      const keyIndent = ports[1]?.length ?? 0
      entries.push(...entriesBelow(file, lines, index + 1, keyIndent))
    } else {
      entries.push(...inlineEntries(file, index + 1, inline))
    }
  })
  return entries
}

/** The entries of a list written on the line of its key, such as `["80:80"]`. */
function inlineEntries(file: string, line: number, inline: string): Entry[] {
  const list = /^(?:!reset\s+)?\[(.*)\]$/.exec(inline)
  const items = (list?.[1] ?? inline)
    .split(',')
    .map((item) => item.trim())
    .filter((item) => item !== '')
  return items.map((text) => ({ file, line, text, hostIp: shortHostIp(text) }))
}

/**
 * The list entries that start at `start`, until a line indented no more
 * than the `ports:` key.
 */
function entriesBelow(
  file: string,
  lines: string[],
  start: number,
  keyIndent: number,
): Entry[] {
  const entries: Entry[] = []
  let current: Entry | null = null
  for (let index = start; index < lines.length; index++) {
    const line = lines[index] ?? ''
    if (/^\s*(?:#.*)?$/.test(line)) continue
    if (indentOf(line) <= keyIndent) break
    const item = /^\s*-\s+(.*)$/.exec(line)
    if (item !== null) {
      const value = item[1] ?? ''
      current = {
        file,
        line: index + 1,
        text: value,
        hostIp: shortHostIp(value),
      }
      entries.push(current)
      continue
    }
    const hostIp = /^\s*host_ip:\s*['"]?([^'"\s]*)/.exec(line)
    if (current !== null && hostIp !== null) current.hostIp = hostIp[1] ?? ''
  }
  return entries
}

/**
 * The host address of a port in the short syntax, such as `127.0.0.1` in
 * `127.0.0.1:8000:8000`. It is empty when the entry names none, or when it
 * is in the long syntax.
 */
function shortHostIp(value: string): string {
  const spec = value.replace(/^['"]|['"]$/g, '')
  const ipv6 = /^(\[[^\]]*\]):/.exec(spec)
  if (ipv6 !== null) return ipv6[1] ?? ''
  const parts = spec.split(':')
  return parts.length >= 3 ? (parts[0] ?? '') : ''
}

/** The number of spaces before the first character of a line. */
function indentOf(line: string): number {
  return line.length - line.trimStart().length
}
