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

// Le forme vere: `update --check --json` (test_nexgen_update_json.py) e il riepilogo di
// `skills|mcp update --check --json` (thirdparty_summary.py, thirdparty_update.py).
const ENGINE_CHECK = {
  from: 'v4.0.0',
  to: 'v4.1.0',
  updated: false,
  available: true,
  steps: [{ name: 'fetch', outcome: 'ok', seconds: 1.2 }],
  rolled_back: false,
  doctor: null,
  error: null,
  notes: ['- Cambiato: gli interruttori'],
  seconds: 1.4
}
const SKILLS_CHECK = {
  ok: true,
  checked_at: 1796,
  updated: [],
  waiting: [
    { name: 'seo-helper', kind: 'skill', from: 'a1b2c3d', to: 'e4f5a6b', tier: 'hold', reason: 'lo script è cambiato', approvable: true, refused: false, command: 'nexgen skills update --approve seo-helper' },
    { name: 'notes', kind: 'skill', from: '1.0.0', to: '1.0.1', tier: 'auto', reason: '', approvable: false, refused: false, command: 'nexgen skills update notes' }
  ],
  retired: [{ name: 'old', kind: 'skill', version: '0.9.0', publisher_says: 'deprecated', todo: 'The publisher withdrew this version: pick another one.' }],
  unchanged: 3,
  rolled_back: [],
  published: false,
  notes: []
}
const MCP_CHECK = { ...SKILLS_CHECK, waiting: [], retired: [], unchanged: 1 }

const CHECK_OK: FakeRule[] = [
  { match: 'update --check --json', exact: true, out: JSON.stringify(ENGINE_CHECK) },
  { match: 'skills update --check', out: JSON.stringify(SKILLS_CHECK) },
  { match: 'mcp update --check', out: JSON.stringify(MCP_CHECK) }
]

test('controllo: versione nuova, voci pronte, in attesa e ritirate, e quante sono già a posto', async () => {
  await withEngine(CHECK_OK, async (live, calls) => {
    const result = (await live.request('aggiornamenti.get')) as Aggiornamenti
    assert.ok(result.engine.ok && result.engine.value.available)
    if (result.engine.ok) assert.deepEqual(result.engine.value, { current: 'v4.0.0', latest: 'v4.1.0', available: true, notes: ['- Cambiato: gli interruttori'] })
    assert.ok(result.skills.ok)
    if (result.skills.ok) {
      assert.deepEqual(result.skills.value.items.map((item) => `${item.name}:${item.state}:${item.approvable}`), ['seo-helper:waiting:true', 'notes:ready:false', 'old:retired:false'])
      assert.equal(result.skills.value.unchanged, 3)
    }
    assert.ok(result.mcp.ok)
    if (result.mcp.ok) assert.deepEqual(result.mcp.value, { items: [], unchanged: 1 })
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
    [{ match: 'update --check --json', exact: true, out: '{"from": ' }, { match: 'skills update --check', code: 1, err: 'rete non raggiungibile\n' }, CHECK_OK[2] as FakeRule],
    async (live) => {
      const result = (await live.request('aggiornamenti.get')) as Aggiornamenti
      assert.equal(result.engine.ok, false)
      assert.equal(result.skills.ok, false)
      if (!result.skills.ok) assert.equal(result.skills.message, 'rete non raggiungibile')
      assert.equal(result.mcp.ok, true)
    }
  )
})

const UPDATE_DONE = {
  from: 'v4.0.0',
  to: 'v4.1.0',
  updated: true,
  available: true,
  steps: [
    { name: 'fetch', outcome: 'ok', seconds: 1 },
    { name: 'merge', outcome: 'ok', seconds: 2 },
    { name: 'apply', outcome: 'ok', seconds: 4 }
  ],
  rolled_back: false,
  doctor: { before: { fail: 0, ok: 5, warn: 0 }, after: { fail: 0, ok: 5, warn: 0 } },
  error: null,
  notes: [],
  seconds: 9
}

async function waitForEnd(live: Awaited<ReturnType<typeof mountWorker>>): Promise<void> {
  for (let i = 0; i < 100 && !live.posts.some((post) => post.event === 'aggiornamento.fine'); i++) {
    await new Promise<void>((resolve) => setTimeout(resolve as () => void, 50))
  }
}

test('aggiorna: le righe di avanzamento arrivano una alla volta, la fine dice la versione', async () => {
  await withEngine([{ match: 'update --yes --json', errLines: ['1/6 Cerco la versione...', '3/6 Porto il codice...', 'una riga che non è un passo'], out: JSON.stringify(UPDATE_DONE) }], async (live, calls) => {
    const start = (await live.request('aggiornamento.avvia', { locale: 'it' })) as UpdateStart
    assert.deepEqual(start, { ok: true })
    await waitForEnd(live)
    assert.deepEqual(
      live.posts.map((post) => post.event),
      ['aggiornamento.passo', 'aggiornamento.passo', 'aggiornamento.fine']
    )
    assert.deepEqual(live.posts[0]?.payload, { label: 'Cerco la versione...', status: 'running' })
    assert.deepEqual(live.posts[1]?.payload, { label: 'Porto il codice...', status: 'running' })
    const end = live.posts[2]?.payload as { ok: boolean; sentence: string; steps: unknown[] }
    assert.equal(end.ok, true)
    assert.equal(end.sentence, 'Il motore è aggiornato alla versione v4.1.0.')
    assert.equal(end.steps.length, 3)
    assert.deepEqual(calls(), ['update --yes --json'])
  })
})

test('aggiorna: niente da fare è un esito buono che lo dice', async () => {
  await withEngine([{ match: 'update --yes --json', out: JSON.stringify({ ...UPDATE_DONE, to: null, updated: false, available: false, steps: [] }) }], async (live) => {
    await live.request('aggiornamento.avvia', { locale: 'it' })
    await waitForEnd(live)
    const end = live.posts.find((post) => post.event === 'aggiornamento.fine')?.payload as { ok: boolean; sentence: string }
    assert.equal(end.ok, true)
    assert.equal(end.sentence, "Il motore era già all'ultima versione.")
  })
})

test('aggiorna: se il motore rifiuta, la fine porta la sua frase e il suo rimedio', async () => {
  const failed = {
    ...UPDATE_DONE,
    updated: false,
    rolled_back: true,
    steps: [{ name: 'apply', outcome: 'timeout', seconds: 600 }],
    error: { step: 'apply', message: 'apply ha superato il tempo', remedy: 'Rilancia con NEXGEN_UPDATE_TIMEOUT_SCALE=3.' }
  }
  await withEngine([{ match: 'update --yes', code: 1, errLines: ['5/6 Riallineo...'], out: JSON.stringify(failed) }], async (live) => {
    await live.request('aggiornamento.avvia', { locale: 'it' })
    await waitForEnd(live)
    const end = live.posts.find((post) => post.event === 'aggiornamento.fine')?.payload as { ok: boolean; sentence: string; remedy: string }
    assert.equal(end.ok, false)
    assert.equal(end.sentence, "apply ha superato il tempo Il motore è tornato com'era.")
    assert.equal(end.remedy, 'Rilancia con NEXGEN_UPDATE_TIMEOUT_SCALE=3.')
  })
})

test('aggiorna: un rifiuto senza oggetto usa la riga di errore e il rimedio generico', async () => {
  await withEngine([{ match: 'update --yes', code: 1, err: 'ci sono modifiche non salvate nel motore\n' }], async (live) => {
    await live.request('aggiornamento.avvia')
    await waitForEnd(live)
    const end = live.posts.find((post) => post.event === 'aggiornamento.fine')?.payload as { ok: boolean; sentence: string; remedy: string }
    assert.equal(end.ok, false)
    assert.equal(end.sentence, 'ci sono modifiche non salvate nel motore')
    assert.match(end.remedy, /nexgen doctor/)
  })
})

// `--show --json` (thirdparty_show.py) e `--approve --json` (il riepilogo, thirdparty_update.py).
const SHOW = {
  ok: true,
  name: 'seo-helper',
  kind: 'skill',
  tier: 'hold',
  from: 'a1b2c3d',
  to: 'e4f5a6b',
  reason: 'lo script è cambiato',
  reasons: [],
  approvable: true,
  files: [{ path: 'SKILL.md', added: 2, removed: 1 }],
  lines_added: 2,
  lines_removed: 1,
  diff: '- vecchio\n+ nuovo',
  truncated: false,
  notes: [],
  command: 'nexgen skills update --approve seo-helper'
}
const APPROVED = { ...SKILLS_CHECK, updated: [{ name: 'seo-helper', kind: 'skill', from: 'a1b2c3d', to: 'e4f5a6b', target: null }], waiting: [], retired: [] }

test('vedi e approva: il testo del motore, e il suo rifiuto', async () => {
  await withEngine(
    [
      { match: 'skills update --show seo-helper --json', out: JSON.stringify(SHOW) },
      { match: 'skills update --approve seo-helper --json', out: JSON.stringify(APPROVED) },
      { match: 'mcp update --approve maps --json', code: 1, out: JSON.stringify({ ...MCP_CHECK, ok: false, notes: ["Nothing is waiting for 'maps'."] }) }
    ],
    async (live, calls) => {
      const shown = (await live.request('terzi.vedi', { kind: 'skill', name: 'seo-helper', locale: 'it' })) as ThirdResult
      assert.ok(shown.ok)
      if (shown.ok) {
        assert.match(shown.text, /^seo-helper: a1b2c3d -> e4f5a6b\nlo script è cambiato\n1 file, \+2 -1 righe:\n {2}SKILL\.md {2}\+2 -1\n\n- vecchio\n\+ nuovo$/)
      }
      const done = (await live.request('terzi.approva', { kind: 'skill', name: 'seo-helper' })) as ThirdResult
      assert.equal(done.ok, true)
      const refused = (await live.request('terzi.approva', { kind: 'mcp', name: 'maps' })) as ThirdResult
      assert.equal(refused.ok, false)
      if (!refused.ok) assert.equal(refused.sentence, "Nothing is waiting for 'maps'.")
      assert.deepEqual(calls(), ['skills update --show seo-helper --json', 'skills update --approve seo-helper --json', 'mcp update --approve maps --json'])
    }
  )
})

test('approva: una voce rimessa a posto dal motore dice perché', async () => {
  const back = { ...SKILLS_CHECK, ok: false, updated: [], waiting: [], retired: [], rolled_back: [{ name: 'seo-helper', kind: 'skill', reason: 'il doctor è peggiorato' }] }
  await withEngine([{ match: 'skills update --approve seo-helper', out: JSON.stringify(back) }], async (live) => {
    const result = (await live.request('terzi.approva', { kind: 'skill', name: 'seo-helper' })) as ThirdResult
    assert.equal(result.ok, false)
    if (!result.ok) assert.equal(result.sentence, 'il doctor è peggiorato')
  })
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
