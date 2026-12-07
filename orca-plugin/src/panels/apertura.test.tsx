// Cosa chiede un pannello appena si apre, e cosa chiede solo dopo un bottone.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as stato from './stato'
import * as strumenti from './strumenti'
import { aggiornamentiNuovo, orcaPiano, statoOk, strumentiOk } from './fixtures'

const names = (host: ReturnType<typeof mockHost>) => host.callsOf('plugin.request').map((call) => (call as { name: string }).name)

test('stato: all apertura una richiesta sola; il resto sta dietro un bottone', async () => {
  const host = mockHost({
    requests: {
      'stato.get': { ...statoOk, doctor: null, alignment: null },
      'aggiornamenti.get': aggiornamentiNuovo,
      'orca.get': orcaPiano
    }
  })
  const view = await mount(stato, { host, locale: 'it-IT' })
  await view.settled()
  assert.deepEqual(names(host), ['stato.get'])
  await view.press({ type: 'Button', text: 'Controlla la macchina' })
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  await view.press({ type: 'Button', text: 'Mostra i passi per Orca' })
  assert.deepEqual(names(host), ['stato.get', 'stato.get', 'aggiornamenti.get', 'orca.get'])
  await view.unmount()
})

test('strumenti: all apertura una richiesta sola; chiavi e prove con un bottone', async () => {
  const host = mockHost({ requests: { 'strumenti.get': { ...strumentiOk, checked: false } } })
  const view = await mount(strumenti, { host, locale: 'it-IT' })
  await view.settled()
  assert.deepEqual(names(host), ['strumenti.get'])
  await view.press({ type: 'Button', text: 'Controlla chiavi mancanti' })
  const last = host.callsOf('plugin.request').at(-1) as { input: { details?: boolean } }
  assert.equal(last.input.details, true)
  await view.unmount()
})
