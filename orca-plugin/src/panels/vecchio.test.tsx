// Un motore più vecchio del pannello, o che non risponde: si dice perché, con il rimedio, e non
// si mostra mai una lista vuota senza spiegazione.
import { assert, mockHost, mount, mountWorker, test } from 'orca/testing'
import { forgetReads } from '../engine-queue'
import { fakeNexgen } from '../fake-nexgen'
import type { FakeRule } from '../fake-nexgen'
import * as worker from '../worker'
import * as stato from './stato'
import * as strumenti from './strumenti'
import type { Stato, Strumenti } from '../types'

const REMEDY = /Aggiorna NeXgen Engine: nexgen update/

async function answers(rules: FakeRule[], name: 'stato.get' | 'strumenti.get', input: Record<string, unknown> = {}) {
  forgetReads()
  const fake = fakeNexgen(rules)
  try {
    const live = await mountWorker(worker, { host: mockHost({ settings: { nexgenPath: fake.path } }) })
    return await live.request(name, { locale: 'it', ...input } as never)
  } finally {
    fake.cleanup()
  }
}

// Quello che risponde NeXgen 3.4.0 installato a un'opzione che non ha.
const OLD: FakeRule[] = [{ match: 'info', code: 2, err: 'nexgen: error: unrecognized arguments: --no-doctor\n' }]

for (const [name, panel] of [['stato.get', stato], ['strumenti.get', strumenti]] as const) {
  test(`${name}: con un motore vecchio una riga con il rimedio, senza liste vuote`, async () => {
    const answer = await answers(OLD, name)
    const host = mockHost({ requests: { [name]: answer } })
    const view = await mount(panel, { host, locale: 'it-IT' })
    await view.settled()
    assert.ok(view.find({ text: REMEDY }))
    assert.equal(view.find({ type: 'EmptyState' }), null)
    assert.equal(view.find({ text: /Strumenti per ogni CLI|0 accesi/ }), null)
    await view.unmount()
  })

  test(`${name}: un motore che non risponde non diventa una lista vuota`, async () => {
    const answer = await answers([{ match: 'info', code: 1, err: 'il Vault non si legge\n' }], name)
    const host = mockHost({ requests: { [name]: answer } })
    const view = await mount(panel, { host, locale: 'it-IT' })
    await view.settled()
    assert.ok(view.find({ text: /il Vault non si legge/ }))
    assert.equal(view.find({ type: 'EmptyState' }), null)
    assert.equal(view.find({ text: /Strumenti per ogni CLI|0 accesi/ }), null)
    await view.unmount()
  })
}

const INFO = JSON.stringify({ version: '4.0.0', extensions: { mcp: [], skills: [{ name: 'a', origin: 'vault', targets: ['claude'] }] } })

test('il controllo della macchina si legge nella forma vera di doctor --summary, anche se esce con 1', async () => {
  // La risposta di `doctor --json --summary` di questo ramo, accorciata: esce con 1 quando qualcosa è rotto.
  const summary = JSON.stringify({ ok: false, fail: 10, passed: 32, warn: 7, undetermined: 9, skipped: 3, problems: [{ id: 'env.state_dir', message: 'La cartella di stato non esiste.', action: 'Creala.' }] })
  const answer = (await answers(
    [{ match: 'info', out: INFO }, { match: 'doctor', code: 1, out: summary }, { match: 'plan --json', out: '{"drift":false}' }],
    'stato.get',
    { check: true }
  )) as Stato
  assert.deepEqual(answer.doctor, { healthy: false, ok: 32, broken: 10, warnings: 7, undetermined: 9, first: { message: 'La cartella di stato non esiste.', action: 'Creala.' } })
  assert.equal(answer.error, null)
})

test('un errore del motore scritto come testo arriva come la sua frase', async () => {
  const refused = JSON.stringify({ ok: false, error: 'Nessun manifest MCP', remedy: 'Lancia nexgen doctor.' })
  const answer = (await answers([{ match: 'info', out: INFO }, { match: 'mcp plan', code: 1, out: refused }], 'strumenti.get', { details: true })) as Strumenti
  assert.match(answer.error ?? '', /Nessun manifest MCP/)
  assert.equal(answer.skills.length, 1, 'le skill lette restano')
})
