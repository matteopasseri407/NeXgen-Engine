// lazy-mcp come gruppo: chiuso non legge niente, aperto mostra ogni server dietro il gateway.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './strumenti'
import { gatewayDentro, strumentiConGateway } from './fixtures'
import type { Gateway } from '../types'

const answer = (sentence: string, changed = true) => ({ ok: true, changed, needsSync: false, applied: false, reason: null, sentence })

test('chiuso: dietro il gateway non si vede e non si chiede niente', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiConGateway } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.ok(view.find({ type: 'Button', text: 'Guarda dentro lazy-mcp (2 server)' }))
  assert.equal(view.find({ testId: 'mcp:firecrawl:claude' }), null)
  assert.ok(view.find({ testId: 'mcp:vault-library:claude' }), 'i server diretti restano in elenco')
  assert.equal(view.find({ testId: 'eager:vault-library' }), null, 'la memoria resta diretta')
  assert.equal(view.find({ testId: 'eager:lazy-mcp' }), null)
  assert.equal(host.callsOf('plugin.request').length, 1)
  await view.unmount()
})

test('aperto: a cosa serve, uso, chiavi mancanti per nome, strumenti noti; poi si richiude', async () => {
  const host = mockHost({ requests: { 'strumenti.get': strumentiConGateway, 'gateway.get': gatewayDentro } })
  const view = await mount(panel, { host, locale: 'it-IT' })

  await view.press({ testId: 'gateway:open' })

  assert.ok(view.find({ text: /solo questa macchina.*2026-08-30/ }))
  assert.ok(view.find({ type: 'Text', text: 'Legge le pagine web' }))
  assert.ok(view.find({ type: 'Text', text: 'Mai usato su questa macchina dal 2026-08-30.' }))
  assert.ok(view.find({ type: 'Text', text: 'Chiamate: 12, ultima il 2026-12-05.' }))
  assert.ok(view.find({ type: 'Badge', text: 'manca FIRECRAWL_API_KEY' }))
  assert.ok(view.find({ text: 'Strumenti (2): browser_click, browser_navigate' }))
  assert.ok(view.find({ text: /Strumenti non ancora noti/ }))
  assert.ok(view.find({ testId: 'mcp:firecrawl:claude' }), 'gli interruttori per CLI sono dentro il gruppo')
  assert.equal(view.valueOf({ testId: 'eager:firecrawl' }), false)
  assert.deepEqual(view.errors, [])
  assert.deepEqual(view.refusals, [])

  await view.press({ testId: 'gateway:open' })
  assert.equal(view.find({ testId: 'eager:firecrawl' }), null)
  await view.unmount()
})

test('montare direttamente: anteprima, avviso sul costo, e solo dopo il sì scrive', async () => {
  const seen: string[] = []
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiConGateway,
      'gateway.get': gatewayDentro,
      'mcp.exposure.dry': (input: { name: string; exposure: string }) => {
        seen.push(`dry ${input.name} ${input.exposure}`)
        return answer('I suoi strumenti entreranno in ogni sessione.')
      },
      'mcp.exposure.apply': (input: { name: string; exposure: string }) => {
        seen.push(`apply ${input.name} ${input.exposure}`)
        return answer('Fatto: il server firecrawl ora è montato direttamente.')
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.press({ testId: 'gateway:open' })

  await view.toggle({ testId: 'eager:firecrawl' })
  assert.deepEqual(seen, ['dry firecrawl eager'])
  assert.ok(view.find({ text: /entreranno in ogni sessione/ }))
  await view.press({ type: 'Button', text: 'Annulla' })
  assert.deepEqual(seen, ['dry firecrawl eager'])

  await view.toggle({ testId: 'eager:firecrawl' })
  await view.press({ testId: 'eager:confirm:firecrawl' })
  assert.deepEqual(seen, ['dry firecrawl eager', 'dry firecrawl eager', 'apply firecrawl eager'])
  assert.ok(view.find({ text: /ora è montato direttamente/ }))
  await view.unmount()
})

test('un server diretto si può rimettere dietro il gateway; il rifiuto del motore si legge', async () => {
  const host = mockHost({
    requests: {
      'strumenti.get': strumentiConGateway,
      'mcp.exposure.dry': { ok: false, sentence: "'drive' non è stato spostato, il piano si romperebbe.", remedy: 'Guarda con nexgen mcp plan.' }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })

  assert.equal(view.valueOf({ testId: 'eager:drive' }), true)
  await view.toggle({ testId: 'eager:drive' })

  assert.ok(view.find({ text: /il piano si romperebbe/ }))
  assert.equal(view.find({ testId: 'eager:confirm:drive' }), null)
  await view.unmount()
})

test('un motore che non sa guardare dentro lo dice, in inglese con locale en-US', async () => {
  const old: Gateway = { ok: false, message: 'To look inside lazy-mcp, update NeXgen Engine: nexgen update' }
  const host = mockHost({ requests: { 'strumenti.get': strumentiConGateway, 'gateway.get': old } })
  const view = await mount(panel, { host, locale: 'en-US' })

  await view.press({ type: 'Button', text: 'Look inside lazy-mcp (2 servers)' })

  assert.ok(view.find({ text: /update NeXgen Engine/ }))
  assert.ok(view.find({ testId: 'mcp:firecrawl:claude' }), 'gli interruttori restano usabili')
  await view.unmount()
})
