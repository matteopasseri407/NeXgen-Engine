// Esegue tutti i `*.test.ts(x)` sotto `src/` con `node:test`, senza Orca installato.
import { spawnSync } from 'node:child_process'
import { readdirSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SRC = join(ROOT, 'src')
const TEST_FILE = /\.test\.(?:tsx?|mts|jsx?|mjs)$/i

function collectTests(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name)
    if (entry.isDirectory()) collectTests(full, out)
    else if (entry.isFile() && TEST_FILE.test(entry.name)) out.push(relative(ROOT, full).replace(/\\/g, '/'))
  }
  return out.sort()
}

const files = collectTests(SRC)
const loaderUrl = pathToFileURL(join(ROOT, 'test', 'loader.mjs')).href
const registerCode = `import { register } from 'node:module'; register(${JSON.stringify(loaderUrl)});`
const registerUrl = `data:text/javascript,${encodeURIComponent(registerCode)}`

const res = spawnSync(
  process.execPath,
  ['--enable-source-maps', '--import', registerUrl, '--test', ...files],
  { cwd: ROOT, stdio: 'inherit' }
)
process.exit(res.status ?? 1)
