// `orca plugin test .` esegue questo file in Node, con lo stesso runtime che usa Orca.
import { assert, hostError, mockHost, mount, test } from 'orca/testing'
import * as panel from './strumenti'
import { strumentiAssente, strumentiOk, strumentiVecchio } from './fixtures'
import type { ToggleInput, ToggleResult } from '../types'

const switchOf = (kind: string, name: string, cli: string) => ({ testId: `${kind}:${name}:${cli}` })

test('una scheda per strumento e per skill, con un interruttore per CLI', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiOk } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.equal(view.findAll({ type: 'Switch' }).length, (3 + 2) * 6)
  assert.equal(view.findAll({ type: 'Table' }).length, 0, 'niente tabelle larghe')
  assert.equal(view.valueOf(switchOf('mcp', 'firecrawl', 'claude')), true)
  assert.equal(view.valueOf(switchOf('skill', 'vault-save', 'opencode')), false)
  assert.ok(view.find({ text: 'aspetta FIRECRAWL_API_KEY' }))
  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})

test('un clic prova a vuoto, dice cosa cambia, e solo dopo il sì scrive', async () => {
  const seen: string[] = []
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'interruttore.prova': (input: ToggleInput): ToggleResult => {
        seen.push(`prova ${input.kind} ${input.name} ${input.cli} ${input.on}`)
        return { ok: true, changed: true, needsSync: true, applied: null, reason: null, sentence: 'Codex spegnerà il server firecrawl. Le altre CLI restano come sono.' }
      },
      'interruttore.applica': (input: ToggleInput): ToggleResult => {
        seen.push(`applica ${input.kind} ${input.name} ${input.cli} ${input.on}`)
        return { ok: true, changed: true, needsSync: true, applied: null, reason: null, sentence: 'Fatto: il server firecrawl ora è spento per Codex.' }
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })

  await view.toggle(switchOf('mcp', 'firecrawl', 'codex'))
  assert.deepEqual(seen, ['prova mcp firecrawl codex false'])
  assert.ok(view.find({ text: /Codex spegnerà il server firecrawl/ }))
  assert.equal(view.find(switchOf('mcp', 'firecrawl', 'codex'))?.props.checked, true, 'non cambia finché non confermi')

  await view.press({ type: 'Button', text: 'Sì, spegni' })
  assert.deepEqual(seen, ['prova mcp firecrawl codex false', 'applica mcp firecrawl codex false'])
  assert.ok(view.find({ text: /Fatto: il server firecrawl ora è spento per Codex/ }))
  assert.ok(view.find({ text: 'nexgen sync' }), 'dice come averlo subito')
  assert.equal(host.callsOf('plugin.request').length, 4, 'prova, applica, e due letture dell elenco')
  await view.unmount()
})

test('se il motore ha già allineato, il pannello non dice di allineare', async () => {
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'interruttore.prova': { ok: true, changed: true, needsSync: false, applied: null, reason: null, sentence: 'Codex spegnerà il server firecrawl. Le altre CLI restano come sono.' },
      'interruttore.applica': { ok: true, changed: true, needsSync: false, applied: true, reason: null, sentence: 'Fatto: il server firecrawl ora è spento per Codex.' }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.toggle(switchOf('mcp', 'firecrawl', 'codex'))
  await view.press({ type: 'Button', text: 'Sì, spegni' })
  assert.ok(view.find({ text: /Fatto: il server firecrawl ora è spento per Codex/ }))
  assert.ok(view.find({ text: /già allineato su questa macchina/ }))
  assert.equal(view.find({ text: 'nexgen sync' }), null, 'niente "lancia nexgen sync" quando è già fatto')
  await view.unmount()
})

test('annullare non scrive niente', async () => {
  let wrote = false
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'interruttore.prova': { ok: true, changed: true, needsSync: true, applied: null, reason: null, sentence: 'Claude accenderà la skill vault-save.' },
      'interruttore.applica': () => {
        wrote = true
        return { ok: true, changed: true, needsSync: true, applied: null, reason: null, sentence: '' }
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.toggle(switchOf('skill', 'vault-save', 'opencode'))
  await view.press({ type: 'Button', text: 'Annulla' })
  assert.equal(wrote, false)
  assert.equal(view.find({ text: 'Sì, accendi' }), null)
  await view.unmount()
})

test('quando il motore rifiuta, il pannello dice la sua frase e il rimedio', async () => {
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'interruttore.prova': {
        ok: false,
        sentence: "nessun server chiamato 'firecrawl' nel manifest",
        remedy: 'Premi Rileggi per rileggere l\'elenco.'
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.toggle(switchOf('mcp', 'firecrawl', 'codex'))
  assert.ok(view.find({ text: "nessun server chiamato 'firecrawl' nel manifest" }))
  assert.ok(view.find({ text: /Premi Rileggi per rileggere/ }))
  assert.equal(view.find({ text: 'Sì, spegni' }), null)
  await view.unmount()
})

test('già così: lo dice e non chiede conferma', async () => {
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'interruttore.prova': { ok: true, changed: false, needsSync: false, applied: null, reason: null, sentence: 'Il server firecrawl è già spento per Codex: non cambia niente.' }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.toggle(switchOf('mcp', 'firecrawl', 'codex'))
  assert.ok(view.find({ text: /già spento per Codex/ }))
  assert.equal(view.find({ text: /^Sì,/ }), null)
  await view.unmount()
})

test('se la richiesta al plugin salta, non resta una traccia: una frase e cosa fare', async () => {
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'interruttore.prova': () => {
        throw hostError('action_failed', 'il plugin è fermo')
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.toggle(switchOf('mcp', 'firecrawl', 'codex'))
  assert.ok(view.find({ text: /il plugin è fermo/ }))
  assert.ok(view.find({ text: /Chiudi e riapri il pannello/ }))
  await view.unmount()
})

test('con un motore vecchio gli interruttori restano spenti e la riga dice perché', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiVecchio } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  assert.ok(view.find({ text: 'Gli interruttori servono NeXgen 4.0.' }))
  const switches = view.findAll({ type: 'Switch' })
  assert.equal(switches.length, 30)
  assert.ok(switches.every((item) => item.disabled))
  await view.unmount()
})

test('dice cosa fare quando il motore non c è', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiAssente } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.ok(view.find({ text: /Non trovo il comando nexgen/ }))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('mostra tante CLI quante ne arrivano dal motore', async () => {
  const sevenClis = [
    ...strumentiOk.clis,
    { key: 'claude-desktop', label: 'Claude Desktop' }
  ]
  const sevenOk = {
    ...strumentiOk,
    clis: sevenClis,
    rows: strumentiOk.rows.slice(0, 1).map((row) => ({
      ...row,
      cells: { ...row.cells, 'claude-desktop': 'on' as const }
    })),
    skills: []
  }
  const host = mockHost({ requests: { 'strumenti.get': sevenOk } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  assert.equal(view.findAll({ type: 'Switch' }).length, 7)
  assert.equal(view.valueOf(switchOf('mcp', 'firecrawl', 'claude-desktop')), true)
  assert.equal(view.valueOf(switchOf('mcp', 'firecrawl', 'openclaw')), false)
  await view.unmount()
})

test('un elenco CLI vuoto non inventa interruttori', async () => {
  const host = mockHost({ requests: { 'strumenti.get': { ...strumentiOk, clis: [] } } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  assert.equal(view.findAll({ type: 'Switch' }).length, 0)
  await view.unmount()
})

test('togli server MCP: prova a vuoto, chiede conferma e poi rimuove; server del motore spento con motivo', async () => {
  const seen: string[] = []
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'mcp.remove.dry': (input: { name: string }) => {
        seen.push(`dry ${input.name}`)
        return { ok: true, changed: true, needsSync: false, applied: false, reason: null, sentence: `Il server ${input.name} verrà tolto dall'elenco del motore.` }
      },
      'mcp.remove.apply': (input: { name: string }) => {
        seen.push(`apply ${input.name}`)
        return { ok: true, changed: true, needsSync: false, applied: true, reason: null, sentence: `Fatto: il server ${input.name} è stato tolto.` }
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })

  const engineRemove = view.find({ testId: 'remove:vault-library' })
  assert.ok(engineRemove?.disabled, 'il server del motore ha Togli disabilitato')
  assert.ok(view.find({ text: /Server del motore/ }))

  await view.press({ testId: 'remove:firecrawl' })
  assert.deepEqual(seen, ['dry firecrawl'])
  assert.ok(view.find({ text: /Il server firecrawl verrà tolto/ }))

  await view.press({ type: 'Button', text: 'Annulla' })
  assert.deepEqual(seen, ['dry firecrawl'])

  await view.press({ testId: 'remove:firecrawl' })
  await view.press({ type: 'Button', text: 'Sì, togli' })
  assert.deepEqual(seen, ['dry firecrawl', 'dry firecrawl', 'apply firecrawl'])
  assert.ok(view.find({ text: /Fatto: il server firecrawl è stato tolto/ }))
  assert.ok(view.find({ text: /già allineato su questa macchina/ }))
  await view.unmount()
})

test('mostra il nome della chiave mancante e come inserirla alla tastiera, mai un campo segreto', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiOk } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.ok(view.find({ text: /Chiavi mancanti/ }))
  assert.ok(view.find({ text: /FIRECRAWL_API_KEY/ }))
  assert.ok(view.find({ text: 'nexgen-secrets set FIRECRAWL_API_KEY' }))
  assert.equal(view.findAll({ type: 'Input' }).every((input) => input.props.type !== 'password'), true)
  await view.unmount()
})

test('aggiungi server MCP: modulo corto con anteprima --dry-run e conferma', async () => {
  const seen: string[] = []
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiOk,
      'mcp.add.dry': (input: { name: string; command?: string; targets: string[] }) => {
        seen.push(`dry ${input.name} ${input.command} ${input.targets.join(',')}`)
        return { ok: true, changed: false, needsSync: false, applied: false, reason: null, sentence: `Il server ${input.name} verrà aggiunto per ${input.targets.join(', ')}.` }
      },
      'mcp.add.apply': (input: { name: string }) => {
        seen.push(`apply ${input.name}`)
        return { ok: true, changed: true, needsSync: false, applied: true, reason: null, sentence: `Fatto: il server ${input.name} è stato aggiunto.` }
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })

  await view.press({ testId: 'add-mcp:open' })
  assert.equal(view.findAll({ type: 'Input' }).every((input) => input.props.type !== 'password'), true, 'mai un campo per un segreto')
  await view.type({ testId: 'add-mcp:name' }, 'playwright')
  await view.type({ testId: 'add-mcp:command' }, 'npx')
  await view.type({ testId: 'add-mcp:args' }, '-y @playwright/mcp@latest')
  await view.press({ testId: 'add-mcp:preview' })

  assert.deepEqual(seen, ['dry playwright npx claude,codex,opencode,antigravity,dsh,openclaw'])
  assert.ok(view.find({ text: /Il server playwright verrà aggiunto/ }))

  await view.press({ testId: 'add-mcp:confirm' })
  assert.deepEqual(seen, ['dry playwright npx claude,codex,opencode,antigravity,dsh,openclaw', 'apply playwright'])
  assert.ok(view.find({ text: /Fatto: il server playwright è stato aggiunto/ }))
  await view.unmount()
})

test('skill: anteprima, conferma separata per approvazione e rimozione protetta', async () => {
  const seen: string[] = []
  const host = mockHost({ requests: {
    'strumenti.get': strumentiOk,
    'skill.add.dry': () => ({ ok: true, changed: false, needsSync: false, applied: false, reason: null, sentence: 'In attesa', waiting: true, entry: 'demo: vault', verdict: 'hold', reasons: ['data.json'], plain: 'Revisione necessaria' }),
    'skill.add.apply': (input: { approve?: boolean }) => { seen.push(`add ${input.approve}`); return { ok: true, changed: true, needsSync: false, applied: true, reason: null, sentence: 'Aggiunta', waiting: false } },
    'skill.remove.dry': () => ({ ok: true, changed: true, needsSync: false, applied: false, reason: null, sentence: 'Verrà tolta' }),
    'skill.remove.apply': () => { seen.push('remove'); return { ok: true, changed: true, needsSync: false, applied: true, reason: null, sentence: 'Tol­ta' } }
  } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  assert.equal(view.find({ testId: 'remove-skill:agent-layer-sync' })?.disabled, true)
  await view.press({ testId: 'add-skill:open' })
  await view.type({ testId: 'add-skill:name' }, 'demo')
  await view.type({ testId: 'add-skill:source' }, 'o/r', { replace: true })
  await view.press({ testId: 'add-skill:preview' })
  assert.ok(view.find({ text: /demo: vault/ }))
  assert.ok(view.find({ text: /data.json/ }))
  assert.ok(view.find({ text: /Revisione necessaria/ }))
  await view.press({ testId: 'add-skill:approve' })
  assert.deepEqual(seen, [])
  await view.press({ testId: 'add-skill:confirm-approve' })
  assert.deepEqual(seen, ['add true'])
  await view.press({ testId: 'remove-skill:vault-save' })
  assert.deepEqual(seen, ['add true'])
  await view.press({ testId: 'remove-skill:confirm' })
  assert.deepEqual(seen, ['add true', 'remove'])
  await view.unmount()
})

test('inglese: strumenti, rimozione e modulo aggiunta mostrano testi in inglese con locale en-US', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiOk } })
  const view = await mount(panel, { host, locale: 'en-US' })

  assert.ok(view.find({ text: 'Tools and skills' }))
  assert.ok(view.find({ text: /Missing keys/ }))
  assert.ok(view.find({ text: /Engine server: cannot be removed here/ }))
  assert.ok(view.find({ type: 'Button', text: 'Add MCP server' }))
  assert.ok(view.find({ type: 'Button', text: 'Add skill' }))
  assert.ok(view.find({ text: /Engine skill: use the switches/ }))
  assert.ok(view.find({ type: 'Button', text: 'Remove' }))
  await view.unmount()
})
