// "Preparazione di Orca" nel pannello Stato.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './stato'
import { orcaPiano, statoOk } from './fixtures'

test('ogni passo ha il suo stato, e la riga da copiare solo quando tocca alla persona', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'orca.get': orcaPiano } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Mostra i passi per Orca' })
  assert.ok(view.find({ text: 'Orca installato' }))
  assert.ok(view.find({ text: 'Fatto' }))
  assert.ok(view.find({ text: 'Non serve qui' }))
  assert.ok(view.find({ text: 'Resta una cosa da fare.' }) || view.find({ text: /Restano 2 cose da fare/ }))
  const lines = view.findAll({ type: 'Code' }).map((item) => item.text)
  assert.deepEqual(lines, ['orca plugin install nexgen.panel'], 'la riga del bot non si copia')
  assert.ok(view.find({ text: /Lo propone un bot dalla scheda di Orca/ }))
  assert.equal(view.find({ type: 'Button', text: /bot|squadra/i }), null, 'nessun bottone crea bot')
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('un motore che non sa elencare i passi lo dice e dice cosa fare', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'orca.get': { ok: false, message: 'invalid choice', outdated: true } } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Mostra i passi per Orca' })
  assert.ok(view.find({ text: /Questo motore non sa ancora elencare i passi per Orca/ }))
  await view.unmount()
})

test('un errore del motore è una frase, con il comando da provare a mano', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'orca.get': { ok: false, message: 'Orca non risponde', outdated: false } } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Mostra i passi per Orca' })
  assert.ok(view.find({ text: /Orca non risponde/ }))
  assert.ok(view.find({ text: /nexgen orca plan/ }))
  await view.unmount()
})

test('inglese: preparazione Orca mostra i testi in inglese con locale en-US', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'orca.get': orcaPiano } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Show Orca setup steps' })
  assert.ok(view.find({ text: 'Orca setup' }))
  assert.ok(view.find({ text: 'Orca installed' }))
  assert.ok(view.find({ text: 'Done' }))
  await view.unmount()
})
