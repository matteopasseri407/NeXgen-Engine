// `orca plugin test .` esegue questo file in Node, con lo stesso runtime che usa Orca.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './stato'
import { statoAssente, statoOk } from './fixtures'

test('racconta versione, allineamento e doctor', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk } })
  const view = await mount(panel, { host })

  assert.ok(view.find({ text: '3.4.0' }), 'la versione del motore')
  assert.ok(view.find({ text: /Alcune configurazioni/ }), 'le cose da rifare')
  assert.ok(view.find({ text: /53 passati, 13 avvisi/ }), 'il verdetto del doctor')
  assert.equal(view.find({ type: 'Callout' })?.props.title, "C'è qualcosa da rifare")

  // La tabella la disegna Orca: le righe stanno nelle props, non nel testo.
  const table = view.find({ type: 'Table' })
  const rows = table?.props.rows as { key: string; cells: Record<string, unknown> }[]
  assert.equal(rows.length, 4)
  assert.equal(rows[0]?.cells.cli, 'Claude')

  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})

test('dice cosa fare quando il motore non c è', async () => {
  const host = mockHost({ requests: { 'stato.get': statoAssente } })
  const view = await mount(panel, { host })

  assert.ok(view.find({ text: /Non trovo il comando nexgen/ }))
  assert.ok(view.find({ text: /Percorso di nexgen/ }), 'la strada per indicare il percorso')
  assert.deepEqual(view.errors, [])
  await view.unmount()
})
