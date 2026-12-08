// Il worker del gruppo: le righe di comando che partono, cosa legge e cosa rifiuta. Il motore è finto.
import { assert, test } from 'orca/testing'
import { forgetReads } from './engine-queue'
import { fakeNexgen } from './fake-nexgen'
import { loadGateway, runExposure } from './gateway'
import type { Engine } from './types'

const engineAt = (path: string): Engine => ({ found: true, path, how: 'settings', tried: [path], refused: null })

const INSIDE = JSON.stringify({
  ok: true,
  since: '2026-08-30',
  servers: [
    { server: 'firecrawl', purpose: null, calls: 0, loads: 1, last_used: null, missing_env: ['FIRECRAWL_API_KEY'], tools: ['scrape'], tools_source: 'used', direct_clis: [] },
    { purpose: 'senza nome' }
  ]
})

test('legge dentro il gateway con un solo comando di lettura', async () => {
  forgetReads()
  const fake = fakeNexgen([{ match: 'mcp plan --inside --json', exact: true, out: INSIDE }])
  try {
    const answer = await loadGateway(engineAt(fake.path), 'it')
    assert.ok(answer.ok)
    assert.equal(answer.since, '2026-08-30')
    assert.deepEqual(answer.servers.map((server) => [server.name, server.calls, server.missingEnv, server.toolsSource]), [
      ['firecrawl', 0, ['FIRECRAWL_API_KEY'], 'used']
    ])
    assert.deepEqual(fake.calls(), ['mcp plan --inside --json'])
  } finally {
    fake.cleanup()
  }
})

test('con un motore che non conosce --inside dice di aggiornare', async () => {
  forgetReads()
  const fake = fakeNexgen([{ match: 'mcp plan', err: 'nexgen: error: unrecognized arguments: --inside\n', code: 2 }])
  try {
    const answer = await loadGateway(engineAt(fake.path), 'it')
    assert.equal(answer.ok, false)
    assert.ok(!answer.ok && /nexgen update/.test(answer.message))
  } finally {
    fake.cleanup()
  }
})

test('sposta con la prova a vuoto prima, e dice il costo del montaggio diretto', async () => {
  const done = (dry: boolean) => JSON.stringify({ ok: true, changed: true, needs_sync: false, applied: !dry, clis: ['claude', 'codex'] })
  const fake = fakeNexgen([
    { match: 'mcp exposure tickets eager --json --dry-run', exact: true, out: done(true) },
    { match: 'mcp exposure tickets eager --json', exact: true, out: done(false) }
  ])
  try {
    const engine = engineAt(fake.path)
    const preview = await runExposure(engine, { name: 'tickets', exposure: 'eager', locale: 'it-IT' }, true)
    assert.ok(preview.ok && /ogni sessione di ogni CLI/.test(preview.sentence) && /Claude/.test(preview.sentence))
    const applied = await runExposure(engine, { name: 'tickets', exposure: 'eager', locale: 'it-IT' }, false)
    assert.ok(applied.ok && applied.applied === true)
    assert.deepEqual(fake.calls(), ['mcp exposure tickets eager --json --dry-run', 'mcp exposure tickets eager --json'])
  } finally {
    fake.cleanup()
  }
})

test('un nome o una scelta non validi non lanciano niente', async () => {
  const fake = fakeNexgen([])
  try {
    for (const input of [{ name: 'a;b', exposure: 'eager' }, { name: 'tickets', exposure: 'sempre' }]) {
      const answer = await runExposure(engineAt(fake.path), input, false)
      assert.equal(answer.ok, false)
    }
    assert.deepEqual(fake.calls(), [])
  } finally {
    fake.cleanup()
  }
})
