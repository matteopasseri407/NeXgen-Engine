// Il peso sul PC: un comando alla volta, una lettura leggera per pannello, niente controllo
// completo né rete senza un bottone, e le letture tenute in memoria.
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import { forgetReads } from './engine-queue'
import { fakeNexgen } from './fake-nexgen'
import type { FakeRule } from './fake-nexgen'
import { findEngine, runEngine } from './nexgen'
import * as worker from './worker'

const INFO = JSON.stringify({ version: '4.0.0', extensions: { mcp: [], skills: [] } })
const OPENING = 'info --json --no-doctor'

async function withWorker(rules: FakeRule[], run: (ask: (name: string, input: unknown) => Promise<unknown>, calls: () => string[]) => Promise<void>) {
  forgetReads()
  const fake = fakeNexgen(rules)
  try {
    const live = await mountWorker(worker, { host: mockHost({ settings: { nexgenPath: fake.path } }) })
    await run((name, input) => live.request(name, input as never), fake.calls)
  } finally {
    fake.cleanup()
  }
}

test('due comandi chiesti insieme partono uno dopo l altro', async () => {
  const fake = fakeNexgen([
    { match: 'info', sleepMs: 700 },
    { match: 'plan', sleepMs: 100 }
  ])
  try {
    const engine = findEngine(fake.path)
    await Promise.all([runEngine(engine, ['info', '--json'], 30_000), runEngine(engine, ['plan', '--json'], 30_000)])
    assert.deepEqual(fake.calls(), ['info --json', 'fine info --json', 'plan --json', 'fine plan --json'])
  } finally {
    fake.cleanup()
  }
})

test('all apertura dei due pannelli parte un comando solo, e non è il controllo completo', async () => {
  await withWorker([{ match: 'info', out: INFO }], async (ask, calls) => {
    await Promise.all([ask('stato.get', { locale: 'it' }), ask('strumenti.get', { locale: 'it' })])
    assert.deepEqual(calls(), [OPENING])
  })
})

test('la lettura resta in memoria; Rileggi e una scrittura la rifanno', async () => {
  const target = JSON.stringify({ changed: true, applied: true, needs_sync: false })
  await withWorker([{ match: 'info', out: INFO }, { match: 'mcp target', out: target }], async (ask, calls) => {
    await ask('strumenti.get', { locale: 'it' })
    await ask('strumenti.get', { locale: 'it' })
    assert.equal(calls().length, 1)
    await ask('strumenti.get', { locale: 'it', fresh: true })
    assert.equal(calls().length, 2)
    await ask('interruttore.applica', { kind: 'mcp', name: 'firecrawl', cli: 'codex', on: false, locale: 'it' })
    await ask('strumenti.get', { locale: 'it' })
    assert.deepEqual(calls().slice(2), ['mcp target firecrawl --cli codex off --json', OPENING])
  })
})

test('controllo della macchina e chiavi partono solo quando si chiedono', async () => {
  const rules: FakeRule[] = [
    { match: 'info', out: INFO },
    { match: 'mcp plan', out: JSON.stringify({ rows: [] }) },
    { match: 'secret status', out: JSON.stringify({ missing: [] }) },
    { match: 'doctor', out: JSON.stringify({ ok: true, passed: 3, fail: 0, warn: 0, undetermined: 0, problems: [] }) },
    { match: 'plan --json', out: JSON.stringify({ drift: false, per_cli: { claude: {} } }) }
  ]
  await withWorker(rules, async (ask, calls) => {
    await ask('stato.get', { locale: 'it', check: true })
    assert.deepEqual(calls(), [OPENING, 'doctor --json --summary', 'plan --json'])
    await ask('strumenti.get', { locale: 'it', details: true })
    assert.deepEqual(calls().slice(3), ['mcp plan --json', 'secret status --json'])
  })
})
