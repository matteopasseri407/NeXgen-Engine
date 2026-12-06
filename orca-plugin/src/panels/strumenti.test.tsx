// `orca plugin test .` esegue questo file in Node, con lo stesso runtime che usa Orca.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './strumenti'
import { strumentiAssente, strumentiOk } from './fixtures'

test('una riga per server, con le quattro CLI', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiOk } })
  const view = await mount(panel, { host })

  assert.ok(view.find({ text: '3 voci' }))
  const tables = view.findAll({ type: 'Table' })
  assert.equal(tables.length, 2)

  const server = tables[0]?.props.rows as { key: string; cells: Record<string, unknown> }[]
  assert.equal(server.length, 3)
  assert.equal(server[0]?.cells.name, 'firecrawl')
  assert.equal(server[0]?.cells.claude, 'richiesta')
  assert.equal(server[2]?.cells.claude, 'acceso')
  assert.equal(server[0]?.cells.antigravity, 'richiesta')

  assert.ok(view.find({ text: /Aspettano una chiave: firecrawl/ }))

  const skills = tables[1]?.props.rows as { key: string; cells: Record<string, unknown> }[]
  assert.equal(skills.length, 2)
  assert.equal(skills[0]?.cells.origin, 'motore')
  assert.equal(skills[1]?.cells.mode, 'a richiesta')

  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})

test('dice cosa fare quando il motore non c è', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiAssente } })
  const view = await mount(panel, { host })

  assert.ok(view.find({ text: /Non trovo il comando nexgen/ }))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})
