// Il lancio del motore non deve mai far comparire una finestra: si prova dalla forma dell'avvio
// (programma, argomenti, flag), senza aprire niente. Il launcher di prova è reso dal modello vero
// del motore (`nexgen_core/shims.py`): se il motore ne cambia le righe, questo test lo dice.
import { assert, test } from 'orca/testing'
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fakeNexgen } from './fake-nexgen'
import { planLaunch } from './launch'
import { findEngine, runEngine } from './nexgen'

const SRC = `${process.cwd()}/src`

function installed(provisioned: boolean) {
  const home = mkdtempSync(join(tmpdir(), 'nexgen-casa-'))
  const engine = join(home, 'engine', '03-INFRA')
  const entry = join(engine, 'scripts', 'nexgen_core', 'cli', '__init__.py')
  const runtime = join(home, 'runtime')
  mkdirSync(join(engine, 'scripts', 'nexgen_core', 'cli'), { recursive: true })
  mkdirSync(join(runtime, 'Scripts'), { recursive: true })
  writeFileSync(entry, '')
  writeFileSync(join(runtime, 'Scripts', 'python.exe'), '')
  if (provisioned) writeFileSync(join(runtime, '.provisioned'), '')
  const shims = readFileSync(`${process.cwd()}/../03-INFRA/scripts/nexgen_core/shims.py`, 'utf8')
  const template = /_WINDOWS_TEMPLATE = """([\s\S]*?)"""/.exec(shims)?.[1] ?? ''
  const launcher = join(home, 'nexgen.cmd')
  writeFileSync(
    launcher,
    template.replace(/\\\\/g, '\\').replace('{note}', 'prova').replace('{entry}', entry).replace('{runtime}', runtime).replace(/\{prefix\}/g, '')
  )
  return { home, engine, entry, runtime, launcher, cleanup: () => rmSync(home, { recursive: true, force: true }) }
}

test('Windows: il launcher .cmd si salta e parte il Python del motore, senza finestra', () => {
  const box = installed(true)
  try {
    const plan = planLaunch(box.launcher, ['info', '--json'], true, {})
    assert.equal(plan.file.replace(/\\/g, '/'), join(box.runtime, 'Scripts', 'python.exe').replace(/\\/g, '/'))
    assert.deepEqual(plan.args, [box.entry, 'info', '--json'])
    assert.equal(plan.options.windowsHide, true)
    assert.equal(plan.options.windowsVerbatimArguments, false)
    assert.equal(String(plan.options.env?.AGENT_ENGINE_ROOT).replace(/\\/g, '/'), box.engine.replace(/\\/g, '/'))
  } finally {
    box.cleanup()
  }
})

test('Windows: senza ambiente del motore resta cmd.exe, ma sempre con la finestra nascosta', () => {
  const box = installed(false)
  try {
    const plan = planLaunch(box.launcher, ['info', '--json'], true, {})
    assert.equal(plan.file, 'cmd.exe')
    assert.equal(plan.options.windowsHide, true)
    assert.equal(plan.options.windowsVerbatimArguments, true)
  } finally {
    box.cleanup()
  }
})

test('fuori da Windows il programma parte com è', () => {
  const plan = planLaunch('/home/a/.local/bin/nexgen', ['plan', '--json'], false, {})
  assert.equal(plan.file, '/home/a/.local/bin/nexgen')
  assert.deepEqual(plan.args, ['plan', '--json'])
  assert.equal(plan.options.windowsHide, true)
})

test('i processi partono da un file solo, mai staccati e mai con una shell', () => {
  const sources = [...readdirSync(SRC, { recursive: true })]
    .map((name) => String(name).replace(/\\/g, '/'))
    .filter((name) => /\.tsx?$/.test(name) && !name.includes('.test.') && !name.endsWith('.d.ts'))
  const spawning = sources.filter((name) => /from 'node:child_process'/.test(readFileSync(`${SRC}/${name}`, 'utf8')))
  assert.deepEqual(spawning, ['launch.ts'])
  const code = readFileSync(`${SRC}/launch.ts`, 'utf8')
  assert.ok(!/detached|shell:\s*true|stdio:\s*'inherit'|'start'/.test(code))
  for (const call of code.match(/\bspawn\([^\n]*/g) ?? []) assert.match(call, /options|windowsHide: true/)
})

test('un comando che sfora il tetto si ferma con tutti i suoi figli', async () => {
  const fake = fakeNexgen([{ match: 'info', sleepMs: 60_000 }])
  try {
    const run = await runEngine(findEngine(fake.path), ['info', '--json'], 4_000)
    assert.equal(run.ok, false)
    assert.ok(existsSync(fake.pidFile), 'il comando era partito')
    const pid = Number(readFileSync(fake.pidFile, 'utf8'))
    const alive = (): boolean => {
      try {
        return process.kill(pid, 0)
      } catch {
        return false
      }
    }
    // Il figlio dormirebbe un minuto: se entro venti secondi è sparito, lo ha fermato il tetto.
    for (let tries = 0; alive() && tries < 80; tries += 1) await new Promise<void>((done) => setTimeout(done, 250))
    assert.equal(alive(), false, 'il processo figlio è ancora vivo')
  } finally {
    fake.cleanup()
  }
})
