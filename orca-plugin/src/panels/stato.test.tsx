// `orca plugin test .` esegue questo file in Node, con lo stesso runtime che usa Orca.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './stato'
import { statoAssente, statoOk } from './fixtures'

test('racconta versione, allineamento e doctor', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.ok(view.find({ text: '3.4.0' }), 'la versione del motore')
  assert.ok(view.find({ text: /sistemerà una cosa/ }), 'le cose da sistemare')
  assert.ok(view.find({ text: /53 a posto, 13 da guardare/ }), 'il verdetto del controllo')
  assert.equal(view.findAll({ type: 'Table' }).length, 0, 'niente tabelle larghe')
  assert.ok(view.find({ text: 'Claude' }))
  assert.ok(view.find({ text: '2 accesi, 24 a richiesta, 0 spenti' }))
  assert.equal(statoOk.host, 'workstation-demo')
  assert.ok(!/matteo|passeri/i.test(JSON.stringify(statoOk)))

  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})

test('dice cosa fare quando il motore non c è', async () => {
  const host = mockHost({ requests: { 'stato.get': statoAssente } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.ok(view.find({ text: /Non trovo il comando nexgen/ }))
  assert.ok(view.find({ text: /Percorso di nexgen/ }), 'la strada per indicare il percorso')
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('inglese: mostra stato e messaggi in inglese con locale en-US', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk } })
  const view = await mount(panel, { host, locale: 'en-US' })

  assert.ok(view.find({ text: /Out of sync/ }))
  assert.ok(view.find({ text: /53 ok, 13 warnings/ }))
  assert.ok(view.find({ text: '2 on, 24 on demand, 0 off' }))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})
