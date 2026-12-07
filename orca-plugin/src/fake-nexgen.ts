// Un `nexgen` finto per i test: un vero launcher (.cmd su Windows, script sul resto) che
// risponde con quello che gli si dice e scrive su un file ogni riga di comando ricevuta. Così i
// test passano dallo stesso percorso di lancio del plugin, senza toccare il motore vero.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

/** Una risposta: vale per la prima regola il cui `match` sta nella riga di comando. */
export type FakeRule = {
  match: string
  /** La riga intera deve coincidere, non solo contenerla: serve quando una riga è parte di un'altra. */
  exact?: boolean
  out?: string
  err?: string
  code?: number
  /** Righe scritte su stderr una alla volta, come l'avanzamento di `update --json`. */
  errLines?: string[]
  /** Resta in piedi questo tempo, e scrive il proprio pid in `pidFile`. */
  sleepMs?: number
}

export type FakeEngine = { path: string; pidFile: string; calls(): string[]; cleanup(): void }

const SCRIPT = `
const fs = require('node:fs')
const rules = JSON.parse(fs.readFileSync(__dirname + '/rules.json', 'utf8'))
const line = process.argv.slice(2).join(' ')
fs.appendFileSync(__dirname + '/calls.log', line + '\\n')
const rule = rules.find((r) => (r.exact ? line === r.match : line.includes(r.match)))
if (!rule) {
  process.stderr.write('nexgen: error: argument command: invalid choice\\n')
  process.exit(2)
}
for (const l of rule.errLines || []) process.stderr.write(l + '\\n')
if (rule.out) process.stdout.write(rule.out)
if (rule.err) process.stderr.write(rule.err)
if (rule.sleepMs) {
  fs.writeFileSync(__dirname + '/pid', String(process.pid))
  setTimeout(() => {
    fs.appendFileSync(__dirname + '/calls.log', 'fine ' + line + '\\n')
    process.exit(rule.code || 0)
  }, rule.sleepMs)
} else process.exit(rule.code || 0)
`

export function fakeNexgen(rules: FakeRule[]): FakeEngine {
  const dir = mkdtempSync(join(tmpdir(), 'nexgen-finto-'))
  writeFileSync(join(dir, 'fake.js'), SCRIPT)
  writeFileSync(join(dir, 'rules.json'), JSON.stringify(rules))
  writeFileSync(join(dir, 'calls.log'), '')
  const windows = process.platform === 'win32'
  const path = join(dir, windows ? 'nexgen.cmd' : 'nexgen')
  const node = process.execPath
  const script = join(dir, 'fake.js')
  writeFileSync(
    path,
    windows ? `@"${node}" "${script}" %*\r\n` : `#!/bin/sh\nexec "${node}" "${script}" "$@"\n`,
    { mode: 0o755 }
  )
  return {
    path,
    pidFile: join(dir, 'pid'),
    calls: () =>
      readFileSync(join(dir, 'calls.log'), 'utf8')
        .split(/\r?\n/)
        .filter((line) => line.trim()),
    cleanup: () => rmSync(dir, { recursive: true, force: true })
  }
}
