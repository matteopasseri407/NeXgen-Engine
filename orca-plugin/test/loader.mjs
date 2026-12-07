// Hook ESM per eseguire i test di `orca-plugin` in Node senza l'app Orca installata:
// risolve `orca` / `orca/testing` sui finti locali e compila `.ts`/`.tsx` al volo.
import { existsSync, readFileSync } from 'node:fs'
import { dirname, extname, resolve as resolvePath } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import ts from 'typescript'

const HERE = dirname(fileURLToPath(import.meta.url))
const ORCA_SHIM = pathToFileURL(resolvePath(HERE, 'orca-shim.mjs')).href
const TESTING_SHIM = pathToFileURL(resolvePath(HERE, 'testing-shim.mjs')).href
const EXTS = ['.ts', '.tsx', '.mts', '.js', '.mjs']

function resolveFileCandidate(parentUrl, specifier) {
  const base = resolvePath(dirname(fileURLToPath(parentUrl)), specifier)
  if (extname(base) && existsSync(base)) return pathToFileURL(base).href
  for (const ext of EXTS) {
    if (existsSync(base + ext)) return pathToFileURL(base + ext).href
  }
  for (const ext of EXTS) {
    const idx = resolvePath(base, `index${ext}`)
    if (existsSync(idx)) return pathToFileURL(idx).href
  }
  return null
}

export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'orca' || specifier === 'orca/jsx-runtime' || specifier === 'orca/jsx-dev-runtime') {
    return { url: ORCA_SHIM, shortCircuit: true }
  }
  if (specifier === 'orca/testing') {
    return { url: TESTING_SHIM, shortCircuit: true }
  }
  if ((specifier.startsWith('./') || specifier.startsWith('../')) && context.parentURL?.startsWith('file:')) {
    const hit = resolveFileCandidate(context.parentURL, specifier)
    if (hit) return { url: hit, shortCircuit: true }
  }
  return nextResolve(specifier, context)
}

export async function load(url, context, nextLoad) {
  if (url.startsWith('file:') && (url.endsWith('.ts') || url.endsWith('.tsx'))) {
    const filename = fileURLToPath(url)
    const source = readFileSync(filename, 'utf8')
    const out = ts.transpileModule(source, {
      fileName: filename,
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        module: ts.ModuleKind.ESNext,
        jsx: ts.JsxEmit.ReactJSX,
        jsxImportSource: 'orca',
        inlineSourceMap: true,
        esModuleInterop: true
      }
    })
    return { format: 'module', source: out.outputText, shortCircuit: true }
  }
  return nextLoad(url, context)
}
