// Gli aggiornamenti con un `nexgen` finto: controllo, aggiornamento del motore con i passi
// che arrivano uno alla volta, vedi e approva. Va bene, rifiuto, comando assente, JSON rotto.
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import { fakeNexgen } from './fake-nexgen'
import type { FakeRule } from './fake-nexgen'
import * as worker from './worker'
import type { Aggiornamenti, ThirdResult, UpdateStart } from './types'

async function withEngine(rules: FakeRule[], run: (live: Awaited<ReturnType<typeof mountWorker>>, calls: () => string[]) => Promise<void>) {
  const fake = fakeNexgen(rules)
  try {
    const live = await mountWorker(worker, { host: mockHost({ settings: { nexgenPath: fake.path } }) })
    await run(live, fake.calls)
  } finally {
    fake.cleanup()
  }
}

const CHECK_OK: FakeRule[] = [
  { match: 'update --check --json', exact: true, out: JSON.stringify({ current: '4.0.0', latest: '4.1.0', update_available: true, changelog: ['Cambiato: gli interruttori'] }) },
  { match: 'skills update --check', out: JSON.stringify({ items: [{ name: 'seo-helper', state: 'pending', reason: 'lo script è cambiato' }, { name: 'pdf', state: 'up-to-date' }, { name: 'old', status: 'retired' }] }) },
  { match: 'mcp update --check', out: JSON.stringify([{ server: 'maps', status: 'current' }]) }
]

test('controllo: versione nuova, skill in attesa, ritirate e aggiornate', async () => {
  await withEngine(CHECK_OK, async (live, calls) => {
    const result = (await live.request('aggiornamenti.get')) as Aggiornamenti
    assert.ok(result.engine.ok && result.engine.value.available)
    if (result.engine.ok) assert.deepEqual(result.engine.value, { current: '4.0.0', latest: '4.1.0', available: true, notes: ['Cambiato: gli interruttori'] })
    assert.ok(result.skills.ok)
    if (result.skills.ok) assert.deepEqual(result.skills.value.map((item) => `${item.name}:${item.state}`), ['seo-helper:waiting', 'pdf:current', 'old:retired'])
    assert.ok(result.mcp.ok)
    assert.equal(calls().length, 3)
  })
})

test('controllo: un motore vecchio non conosce i comandi e il pannello lo sa', async () => {
  await withEngine([], async (live) => {
    const result = (await live.request('aggiornamenti.get')) as Aggiornamenti
    assert.deepEqual(result.engine, { ok: false, message: 'nexgen: error: argument command: invalid choice', outdated: true })
    assert.equal(result.skills.ok, false)
  })
})

test('controllo: JSON rotto e rifiuto non fermano gli altri controlli', async () => {
  await withEngine(
    [{ match: 'update --check --json', exact: true, out: '{"current": ' }, { match: 'skills update --check', code: 1, err: 'rete non raggiungibile\n' }, CHECK_OK[2] as FakeRule],
    async (live) => {
      const result = (await live.request('aggiornamenti.get')) as Aggiornamenti
      assert.equal(result.engine.ok, false)
      assert.equal(result.skills.ok, false)
      if (!result.skills.ok) assert.equal(result.skills.message, 'rete non raggiungibile')
      assert.equal(result.mcp.ok, true)
    }
  )
})

test('aggiorna: parte in secondo piano, i passi arrivano uno alla volta e poi la fine', async () => {
  await withEngine([{ match: 'update --yes --json', lines: ['{"step":"Scarico la 4.1.0","status":"ok"}', 'Riallineo le CLI'], out: '' }], async (live, calls) => {
    const start = (await live.request('aggiornamento.avvia')) as UpdateStart
    assert.deepEqual(start, { ok: true })
    for (let i = 0; i < 100 && !live.posts.some((post) => post.event === 'aggiornamento.fine'); i++) {
      await new Promise<void>((resolve) => setTimeout(resolve as () => void, 50))
    }
    assert.deepEqual(
      live.posts.map((post) => post.event),
      ['aggiornamento.passo', 'aggiornamento.passo', 'aggiornamento.fine']
    )
    assert.deepEqual(live.posts[0]?.payload, { label: 'Scarico la 4.1.0', status: 'ok' })
    assert.deepEqual(live.posts[1]?.payload, { label: 'Riallineo le CLI', status: 'running' })
    assert.equal((live.posts[2]?.payload as { ok: boolean }).ok, true)
    assert.deepEqual(calls(), ['update --yes --json'])
  })
})

test('aggiorna: se il motore rifiuta, la fine porta la sua frase e cosa fare', async () => {
  await withEngine([{ match: 'update --yes', code: 1, err: 'ci sono modifiche non salvate nel motore\n' }], async (live) => {
    await live.request('aggiornamento.avvia')
    for (let i = 0; i < 100 && !live.posts.some((post) => post.event === 'aggiornamento.fine'); i++) {
      await new Promise<void>((resolve) => setTimeout(resolve as () => void, 50))
    }
    const end = live.posts.find((post) => post.event === 'aggiornamento.fine')?.payload as { ok: boolean; sentence: string; remedy: string }
    assert.equal(end.ok, false)
    assert.equal(end.sentence, 'ci sono modifiche non salvate nel motore')
    assert.match(end.remedy, /nexgen doctor/)
  })
})

test('vedi e approva: il testo del motore, e il suo rifiuto', async () => {
  await withEngine(
    [
      { match: 'skills update --show seo-helper', out: '- vecchio\n+ nuovo\n' },
      { match: 'skills update --approve seo-helper', out: 'ok\n' },
      { match: 'mcp update --approve maps', code: 1, err: "'maps' non è in attesa\n" }
    ],
    async (live, calls) => {
      const shown = (await live.request('terzi.vedi', { kind: 'skill', name: 'seo-helper' })) as ThirdResult
      assert.deepEqual(shown, { ok: true, text: '- vecchio\n+ nuovo' })
      const done = (await live.request('terzi.approva', { kind: 'skill', name: 'seo-helper' })) as ThirdResult
      assert.equal(done.ok, true)
      const refused = (await live.request('terzi.approva', { kind: 'mcp', name: 'maps' })) as ThirdResult
      assert.equal(refused.ok, false)
      if (!refused.ok) assert.equal(refused.sentence, "'maps' non è in attesa")
      assert.deepEqual(calls(), ['skills update --show seo-helper', 'skills update --approve seo-helper', 'mcp update --approve maps'])
    }
  )
})

test('vedi e approva: un motore vecchio, e nomi non validi che non partono', async () => {
  await withEngine([], async (live, calls) => {
    const old = (await live.request('terzi.vedi', { kind: 'mcp', name: 'maps' })) as ThirdResult
    assert.equal(old.ok, false)
    const before = calls().length
    for (const bad of [{ kind: 'skill', name: '--yes' }, { kind: 'skill', name: 'a b' }, { kind: 'altro', name: 'x' }, null]) {
      const result = (await live.request('terzi.approva', bad as never)) as ThirdResult
      assert.equal(result.ok, false, JSON.stringify(bad))
    }
    assert.equal(calls().length, before)
  })
})
