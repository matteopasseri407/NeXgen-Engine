// Il worker con un `nexgen` finto: ogni azione, nei quattro casi (va bene, il motore rifiuta,
// il comando non esiste, la risposta è rotta). Il motore vero non viene mai toccato.
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import { fakeNexgen } from './fake-nexgen'
import type { FakeRule } from './fake-nexgen'
import * as worker from './worker'
import type { ToggleInput, ToggleResult } from './types'

async function withEngine(rules: FakeRule[], run: (ask: (name: string, input: unknown) => Promise<unknown>, calls: () => string[]) => Promise<void>) {
  const fake = fakeNexgen(rules)
  try {
    const live = await mountWorker(worker, { host: mockHost({ settings: { nexgenPath: fake.path } }) })
    await run((name, input) => live.request(name, input as never), fake.calls)
  } finally {
    fake.cleanup()
  }
}

const target = (over: Partial<ToggleInput> & { locale?: string } = {}): ToggleInput & { locale?: string } => ({
  kind: 'mcp',
  name: 'firecrawl',
  cli: 'codex',
  on: false,
  locale: 'it',
  ...over
})
const answer = (value: unknown) => value as ToggleResult
const payload = (changed: boolean, dry: boolean) =>
  JSON.stringify({ name: 'firecrawl', cli: 'codex', before: true, after: false, changed, needs_sync: changed, dry_run: dry })

test('skill add e remove: anteprima, attesa, approvazione esplicita e errore del motore', async () => {
  const waiting = { ok: true, name: 'demo', changed: false, waiting: true, entry: 'demo: vault', verdict: 'hold', reasons: ['data.json'], plain: 'Revisione necessaria', applied: false }
  await withEngine([
    { match: 'skill add demo --source o/r --cli codex --json --dry-run', exact: true, out: JSON.stringify(waiting) },
    { match: 'skill add demo --source o/r --cli codex --approve --json', exact: true, code: 2, out: JSON.stringify({ ok: false, changed: false, error: 'Rifiutata', remedy: 'Controlla' }) },
    { match: 'skill remove demo --json --dry-run', exact: true, out: JSON.stringify({ ok: true, name: 'demo', changed: true, applied: false, needs_sync: true }) },
    { match: 'skill remove demo --json', exact: true, out: JSON.stringify({ ok: true, name: 'demo', changed: true, applied: true, needs_sync: false }) }
  ], async (ask, calls) => {
    const input = { name: 'demo', source: 'o/r', targets: ['codex'], locale: 'it' }
    const dry = await ask('skill.add.dry', input) as any
    assert.equal(dry.waiting, true)
    assert.equal(dry.entry, 'demo: vault')
    assert.deepEqual(dry.reasons, ['data.json'])
    const rejected = await ask('skill.add.apply', { ...input, approve: true }) as any
    assert.equal(rejected.ok, false)
    assert.equal(rejected.sentence, 'Rifiutata')
    assert.equal(rejected.remedy, 'Controlla')
    assert.equal((await ask('skill.remove.dry', { name: 'demo' }) as any).ok, true)
    assert.equal((await ask('skill.remove.apply', { name: 'demo' }) as any).ok, true)
    assert.equal(calls().length, 4)
  })
})

test('skill locale: anteprima e aggiunta, allineamento mancato e input non sicuri', async () => {
  const entry = '  my-notes:\n    origin: vault\n    targets: ["claude"]'
  const reply = (dry_run: boolean) => JSON.stringify({ ok: true, name: 'my-notes', before: false, after: true, changed: true, needs_sync: !dry_run, dry_run, origin: 'vault', waiting: false, entry, applied: false, reason: 'sync failed', remedy: "Run 'nexgen sync'" })
  await withEngine([
    { match: 'skill add my-notes --source vault --cli claude --path skills/notes --json --dry-run', exact: true, out: reply(true) },
    { match: 'skill add my-notes --source vault --cli claude --path skills/notes --json', exact: true, out: reply(false) }
  ], async (ask, calls) => {
    const input = { name: 'my-notes', source: 'vault', targets: ['claude'], path: 'skills/notes' }
    const dry = await ask('skill.add.dry', input) as any
    assert.equal(dry.entry, entry)
    const applied = await ask('skill.add.apply', input) as any
    assert.equal(applied.needsSync, true)
    assert.match(applied.reason, /Run 'nexgen sync'/)
    assert.equal((await ask('skill.add.dry', { ...input, source: 'https://evil.example/x' }) as any).ok, false)
    assert.equal((await ask('skill.add.dry', { ...input, path: 'x;calc' }) as any).ok, false)
    assert.equal((await ask('skill.add.dry', { ...input, targets: [] }) as any).ok, false)
    assert.equal(calls().length, 2)
  })
})

test('skill di provenienza motore: la protezione resta anche quando la copia è nel vault', async () => {
  const info = JSON.stringify({ version: '4.0.0', extensions: { mcp: [], skills: [{ name: 'engine-copy', origin: 'vault', provenance: 'engine', targets: ['claude'] }] } })
  await withEngine([{ match: 'info --json', out: info }, { match: 'mcp plan', out: JSON.stringify({ rows: [] }) }, { match: 'plan --json', out: JSON.stringify({ per_cli: { claude: {} } }) }], async (ask) => {
    const result = await ask('strumenti.get', {}) as any
    assert.equal(result.skills[0].engineOwned, true)
  })
})

test('interruttore: la prova chiede --dry-run e dice cosa cambierebbe', async () => {
  await withEngine([{ match: '--dry-run', out: payload(true, true) }], async (ask, calls) => {
    const result = answer(await ask('interruttore.prova', target()))
    assert.deepEqual(result, {
      ok: true,
      changed: true,
      needsSync: true,
      applied: null,
      reason: null,
      sentence: 'Codex spegnerà il server firecrawl. Le altre CLI restano come sono.'
    })
    assert.deepEqual(calls(), ['mcp target firecrawl --cli codex off --json --dry-run'])
  })
})

test('interruttore: applicare scrive una volta, senza --dry-run, e vale anche per le skill', async () => {
  await withEngine([{ match: 'skill target', out: payload(true, false) }], async (ask, calls) => {
    const result = answer(await ask('interruttore.applica', target({ kind: 'skill', name: 'vault-save', on: true })))
    assert.equal(result.ok, true)
    if (result.ok) assert.equal(result.sentence, 'Fatto: la skill vault-save ora è accesa per Codex.')
    assert.deepEqual(calls(), ['skill target vault-save --cli codex on --json'])
  })
})

test('interruttore: un motore che ha già allineato (applied) non chiede di allineare', async () => {
  const aligned = JSON.stringify({ name: 'firecrawl', cli: 'codex', before: true, after: false, changed: true, applied: true, needs_sync: false, scope: 'codex' })
  await withEngine([{ match: 'mcp target', out: aligned }], async (ask) => {
    const result = answer(await ask('interruttore.applica', target()))
    assert.equal(result.ok && result.applied, true)
    assert.equal(result.ok && result.needsSync, false)
  })
})

test('interruttore: se il motore non ha potuto allineare, porta la ragione e chiede di allineare', async () => {
  const pending = JSON.stringify({ name: 'firecrawl', cli: 'codex', before: true, after: false, changed: true, applied: false, needs_sync: true, reason: 'file bloccato', remedy: "Run 'nexgen sync' to align it now." })
  await withEngine([{ match: 'mcp target', out: pending }], async (ask) => {
    const result = answer(await ask('interruttore.applica', target()))
    assert.equal(result.ok && result.needsSync, true)
    assert.equal(result.ok && result.reason, 'file bloccato')
  })
})

test('interruttore: già nello stato chiesto, lo dice', async () => {
  await withEngine([{ match: 'mcp target', out: payload(false, true) }], async (ask) => {
    const result = answer(await ask('interruttore.prova', target()))
    assert.equal(result.ok && result.changed, false)
    if (result.ok) assert.equal(result.sentence, 'Il server firecrawl è già spento per Codex: non cambia niente.')
  })
})

test('interruttore: il rifiuto del motore arriva come la sua frase, con un rimedio', async () => {
  await withEngine([{ match: 'mcp target', code: 2, err: "nessun server chiamato 'firecrawl' nel manifest\n" }], async (ask) => {
    const result = answer(await ask('interruttore.applica', target()))
    assert.equal(result.ok, false)
    if (result.ok) return
    assert.equal(result.sentence, "nessun server chiamato 'firecrawl' nel manifest")
    assert.match(result.remedy, /nexgen doctor/)
  })
})

test('interruttore: un motore che non conosce il comando dice che serve la 4.0', async () => {
  await withEngine([], async (ask) => {
    const result = answer(await ask('interruttore.prova', target()))
    assert.equal(result.ok, false)
    if (!result.ok) assert.equal(result.sentence, 'Gli interruttori servono NeXgen 4.0.')
  })
})

test('interruttore: una risposta rotta non diventa un successo', async () => {
  await withEngine([{ match: 'mcp target', out: '{"changed": tru' }], async (ask) => {
    const result = answer(await ask('interruttore.applica', target()))
    assert.equal(result.ok, false)
    if (!result.ok) assert.match(result.sentence, /non capisce/)
  })
})

test('interruttore: un nome o una CLI non validi non arrivano al motore', async () => {
  await withEngine([{ match: 'target', out: payload(true, true) }], async (ask, calls) => {
    for (const bad of [
      target({ name: 'x; calc' }),
      target({ name: '--yes' }),
      target({ cli: 'Bash' as never }),
      target({ cli: 'codex;ls' as never }),
      target({ kind: 'altro' as never }),
      { kind: 'mcp', name: 'firecrawl' },
      'testo',
      null
    ]) {
      const result = answer(await ask('interruttore.applica', bad))
      assert.equal(result.ok, false, JSON.stringify(bad))
    }
    assert.deepEqual(calls(), [])
  })
})

const INFO_NEW = JSON.stringify({
  version: '4.0.0',
  host: 'PC',
  extensions: { mcp: [], skills: [{ name: 'vault-save', origin: 'vault', exposure: 'lazy', in_library: true, targets: ['claude', 'codex'] }] }
})
const MCP_PLAN = JSON.stringify({ rows: [{ server: 'firecrawl', cells: { claude: 'direct', codex: 'gateway', opencode: 'none', antigravity: 'none' } }], problems: [] })

test('elenco: con la 4.0 gli interruttori sono accesi e le skill dicono le loro CLI', async () => {
  await withEngine([{ match: 'info', out: INFO_NEW }, { match: 'mcp plan', out: MCP_PLAN }], async (ask) => {
    const result = (await ask('strumenti.get', { details: true })) as import('./types').Strumenti
    assert.equal(result.switches.available, true)
    assert.deepEqual(result.skills[0]?.cells, { claude: 'on', codex: 'on', opencode: 'off', antigravity: 'off', dsh: 'off', openclaw: 'off' })
    assert.equal(result.rows[0]?.cells.codex, 'request')
  })
})

test('elenco: legge le CLI dinamiche da plan --json (per_cli) oltre le quattro base', async () => {
  const planSix = JSON.stringify({
    drift: false,
    planned_actions: [],
    needs_attention: [],
    per_cli: {
      claude: { aligned: true, diff: [] },
      codex: { aligned: true, diff: [] },
      opencode: { aligned: true, diff: [] },
      antigravity: { aligned: true, diff: [] },
      openclaw: { aligned: true, diff: [] },
      dsh: { aligned: true, diff: [] }
    }
  })
  const mcpPlanSix = JSON.stringify({
    rows: [
      {
        server: 'firecrawl',
        cells: { claude: 'direct', codex: 'gateway', opencode: 'none', antigravity: 'none', openclaw: 'gateway', dsh: 'direct' },
        problems: []
      }
    ],
    problems: []
  })
  const infoSix = JSON.stringify({
    version: '4.0.0',
    host: 'PC',
    extensions: {
      mcp: [{ name: 'firecrawl', placement: { claude: 'direct', codex: 'gateway', opencode: 'none', antigravity: 'none', openclaw: 'gateway', dsh: 'direct' } }],
      skills: [{ name: 'vault-save', origin: 'vault', exposure: 'lazy', in_library: true, targets: ['claude', 'openclaw'] }]
    }
  })
  await withEngine(
    [
      { match: 'info --json', out: infoSix },
      { match: 'mcp plan --json', out: mcpPlanSix },
      { match: 'plan --json', out: planSix },
      { match: 'doctor --json', out: JSON.stringify({ healthy: true, ok_count: 1, broken_count: 0, warning_count: 0, undetermined_count: 0 }) }
    ],
    async (ask) => {
      const stato = (await ask('stato.get', undefined)) as import('./types').Stato
      assert.equal(stato.perCli.length, 6)
      assert.deepEqual(stato.perCli.map((item) => item.cli), ['claude', 'codex', 'opencode', 'antigravity', 'openclaw', 'dsh'])

      const strumenti = (await ask('strumenti.get', undefined)) as import('./types').Strumenti
      assert.equal(strumenti.clis.length, 6)
      assert.equal(strumenti.rows[0]?.cells.openclaw, 'request')
      assert.equal(strumenti.rows[0]?.cells.dsh, 'on')
      assert.equal(strumenti.skills[0]?.cells?.openclaw, 'on')
      assert.equal(strumenti.skills[0]?.cells?.dsh, 'off')
    }
  )
})

test('le CLI sono quelle che il motore nomina, non le sei di ripiego', async () => {
  const info = JSON.stringify({ version: '4.0.0', extensions: { mcp: [{ name: 'firecrawl', placement: { claude: 'direct', dsh: 'absent' } }], skills: [] } })
  await withEngine([{ match: 'info --json', out: info }], async (ask) => {
    const result = await ask('strumenti.get', {}) as import('./types').Strumenti
    assert.deepEqual(result.clis.map((cli) => cli.key), ['claude', 'dsh'])
    assert.deepEqual(result.rows[0]?.cells, { claude: 'on', dsh: 'off' })
  })
})

test('interruttori dsh e openclaw: prova e conferma arrivano al motore', async () => {
  const plan = JSON.stringify({ per_cli: { dsh: {}, openclaw: {} } })
  await withEngine([
    { match: 'info --json', out: INFO_NEW }, { match: 'mcp plan', out: MCP_PLAN }, { match: 'plan --json', out: plan },
    { match: 'mcp target firecrawl --cli dsh on --json --dry-run', exact: true, out: payload(true, true) },
    { match: 'skill target vault-save --cli openclaw on --json', exact: true, out: payload(true, false) }
  ], async (ask, calls) => {
    await ask('strumenti.get', {})
    assert.equal((await ask('interruttore.prova', target({ cli: 'dsh', on: true })) as any).ok, true)
    assert.equal((await ask('interruttore.applica', target({ kind: 'skill', name: 'vault-save', cli: 'openclaw', on: true })) as any).ok, true)
    assert.ok(calls().includes('skill target vault-save --cli openclaw on --json'))
  })
})

test('elenco: con un motore 3.x gli interruttori sono spenti con la riga "serve NeXgen 4.0"', async () => {
  await withEngine([{ match: 'info', out: JSON.stringify({ version: '3.4.0', extensions: { skills: [{ name: 'a', targets: ['claude'] }] } }) }, { match: 'mcp plan', out: MCP_PLAN }], async (ask) => {
    const result = (await ask('strumenti.get', { locale: 'it' })) as import('./types').Strumenti
    assert.deepEqual(result.switches, { available: false, note: 'Gli interruttori servono NeXgen 4.0.' })
  })
})

test('inglese: il worker risponde in inglese quando riceve locale en', async () => {
  await withEngine([{ match: '--dry-run', out: payload(true, true) }], async (ask) => {
    const result = answer(await ask('interruttore.prova', target({ locale: 'en' })))
    assert.equal(result.ok, true)
    if (result.ok) assert.equal(result.sentence, 'Codex will turn off the server firecrawl. Other CLIs stay unchanged.')
  })
})

test('elenco: i server del motore risultano non rimovibili con il motivo', async () => {
  const info = JSON.stringify({
    version: '4.0.0',
    host: 'PC',
    extensions: {
      mcp: [
        { name: 'vault-library', provenance: 'engine', placement: {} },
        { name: 'firecrawl', provenance: 'third-party', placement: {} }
      ],
      skills: []
    }
  })
  const mcpPlan = JSON.stringify({
    rows: [
      { server: 'vault-library', cells: { claude: 'direct', codex: 'direct', opencode: 'direct', antigravity: 'direct' } },
      { server: 'firecrawl', cells: { claude: 'gateway', codex: 'gateway', opencode: 'gateway', antigravity: 'gateway' } }
    ],
    problems: []
  })
  await withEngine([{ match: 'info', out: info }, { match: 'mcp plan', out: mcpPlan }], async (ask) => {
    const result = (await ask('strumenti.get', undefined)) as import('./types').Strumenti
    const engineRow = result.rows.find((row) => row.name === 'vault-library')
    const userRow = result.rows.find((row) => row.name === 'firecrawl')
    assert.equal(engineRow?.removable, false)
    assert.ok(engineRow?.removeReason)
    assert.equal(userRow?.removable, true)
    assert.equal(userRow?.removeReason, null)
  })
})

test('togli MCP: prova --dry-run poi rimuove davvero, rifiuta nomi non validi', async () => {
  await withEngine(
    [
      { match: 'mcp remove firecrawl --json --dry-run', exact: true, out: JSON.stringify({ ok: true, name: 'firecrawl', removed: true, changed: true, needs_sync: false, applied: false, reason: 'dry run' }) },
      { match: 'mcp remove firecrawl --json', exact: true, out: JSON.stringify({ ok: true, name: 'firecrawl', removed: true, changed: true, needs_sync: false, applied: true, reason: null }) }
    ],
    async (ask, calls) => {
      const dry = answer(await ask('mcp.remove.dry', { name: 'firecrawl', locale: 'it' }))
      assert.equal(dry.ok, true)
      if (dry.ok) assert.match(dry.sentence, /firecrawl/)
      const done = answer(await ask('mcp.remove.apply', { name: 'firecrawl', locale: 'it' }))
      assert.equal(done.ok, true)
      if (done.ok) {
        assert.equal(done.applied, true)
        assert.equal(done.needsSync, false)
      }
      const bad = answer(await ask('mcp.remove.apply', { name: 'x; calc' }))
      assert.equal(bad.ok, false)
      assert.deepEqual(calls(), ['mcp remove firecrawl --json --dry-run', 'mcp remove firecrawl --json'])
    }
  )
})

test('togli MCP: gestisce motore vecchio, rifiuto e JSON rotto', async () => {
  await withEngine([], async (ask) => {
    const old = answer(await ask('mcp.remove.dry', { name: 'firecrawl' }))
    assert.equal(old.ok, false)
    if (!old.ok) assert.match(old.sentence, /4\.0/)
  })
  await withEngine([{ match: 'mcp remove', code: 2, out: JSON.stringify({ ok: false, error: { message: "no server named 'x' in the manifest", remedy: 'Check mcp plan.' } }) }], async (ask) => {
    const err = answer(await ask('mcp.remove.apply', { name: 'x' }))
    assert.equal(err.ok, false)
    if (!err.ok) assert.match(err.sentence, /no server named 'x'/)
  })
  await withEngine([{ match: 'mcp remove', out: '{broken' }], async (ask) => {
    const bad = answer(await ask('mcp.remove.apply', { name: 'x', locale: 'it' }))
    assert.equal(bad.ok, false)
    if (!bad.ok) assert.match(bad.sentence, /non capisce/)
  })
})

test('elenco: legge le chiavi mancanti da secret status --json (solo nomi)', async () => {
  await withEngine(
    [
      { match: 'info', out: INFO_NEW },
      { match: 'mcp plan', out: MCP_PLAN },
      { match: 'secret status', out: JSON.stringify({ ok: true, changed: false, missing: [{ name: 'FIRECRAWL_API_KEY', used_by: ['firecrawl'] }], present: 1 }) }
    ],
    async (ask) => {
      const result = (await ask('strumenti.get', { details: true })) as import('./types').Strumenti
      assert.deepEqual(result.missingKeys, [{ name: 'FIRECRAWL_API_KEY', usedBy: ['firecrawl'] }])
    }
  )
})

test('aggiungi MCP: prova --dry-run poi aggiunge davvero, passando URL e argomenti sicuri', async () => {
  const dryOut = JSON.stringify({ ok: true, name: 'playwright', changed: false, needs_sync: false, dry_run: true, applied: false, reason: 'dry run' })
  const applyOut = JSON.stringify({ ok: true, name: 'playwright', changed: true, needs_sync: false, dry_run: false, applied: true, reason: null })
  await withEngine(
    [
      { match: 'mcp add playwright --targets claude,codex --command npx --args=-y --args=@playwright/mcp@latest --json --dry-run', exact: true, out: dryOut },
      { match: 'mcp add playwright --targets claude,codex --command npx --args=-y --args=@playwright/mcp@latest --json', exact: true, out: applyOut },
      { match: 'mcp add docs --targets claude --url https://mcp.example.com/mcp --auth-env DOCS_KEY --json', exact: true, out: JSON.stringify({ ok: true, name: 'docs', changed: true, needs_sync: false, dry_run: false, applied: true, reason: null }) }
    ],
    async (ask, calls) => {
      const dry = answer(await ask('mcp.add.dry', {
        name: 'playwright',
        transport: 'command',
        command: 'npx',
        args: '-y @playwright/mcp@latest',
        targets: ['claude', 'codex'],
        locale: 'it'
      }))
      assert.equal(dry.ok, true)
      if (dry.ok) assert.match(dry.sentence, /playwright/)

      const done = answer(await ask('mcp.add.apply', {
        name: 'playwright',
        transport: 'command',
        command: 'npx',
        args: '-y @playwright/mcp@latest',
        targets: ['claude', 'codex']
      }))
      assert.equal(done.ok, true)
      if (done.ok) assert.equal(done.applied, true)

      const http = answer(await ask('mcp.add.apply', {
        name: 'docs',
        transport: 'url',
        url: 'https://mcp.example.com/mcp',
        authEnv: 'DOCS_KEY',
        targets: ['claude']
      }))
      assert.equal(http.ok, true)
      assert.equal(calls().length, 3)
    }
  )
})

test('aggiungi MCP: input non validi o motore vecchio rifiutati senza eseguire comandi', async () => {
  await withEngine([], async (ask, calls) => {
    for (const bad of [
      { name: 'bad;cmd', transport: 'command', command: 'npx', targets: ['claude'] },
      { name: 'ok', transport: 'url', url: 'ftp://example.com', targets: ['claude'] },
      { name: 'ok', transport: 'url', url: 'https://example.com', authEnv: 'sk-123', targets: ['claude'] },
      { name: 'ok', transport: 'command', command: 'npx', targets: [] }
    ]) {
      const res = answer(await ask('mcp.add.dry', bad))
      assert.equal(res.ok, false, JSON.stringify(bad))
    }
    assert.deepEqual(calls(), [])

    const old = answer(await ask('mcp.add.dry', { name: 'ok', transport: 'command', command: 'npx', targets: ['claude'] }))
    assert.equal(old.ok, false)
    if (!old.ok) assert.match(old.sentence, /4\.0/)
  })
})
