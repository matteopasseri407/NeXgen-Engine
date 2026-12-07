// La sezione "Aggiornamenti" nel pannello Stato, con le risposte del worker finte.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './stato'
import { aggiornamentiNuovo, aggiornamentiVecchio, statoOk } from './fixtures'
import type { ThirdInput, ThirdResult, UpdateRun } from '../types'

test('dice che c è una versione nuova e cosa porta', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'aggiornamenti.get': aggiornamentiNuovo } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  assert.ok(view.find({ text: /C'è una versione nuova del motore: 4.1.0/ }))
  assert.ok(view.find({ text: /Su questa macchina c'è la 4.0.0/ }))
  assert.ok(view.find({ text: /il pannello ora governa gli interruttori/ }))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('Aggiorna lancia l aggiornamento e mostra i passi mentre arrivano', async () => {
  const host = mockHost({
    requests: { 'stato.get': statoOk, 'aggiornamenti.get': aggiornamentiNuovo, 'aggiornamento.avvia': { ok: true } }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  await view.press({ type: 'Button', text: 'Aggiorna' })
  assert.ok(view.find({ type: 'Spinner', label: /Aggiorno il motore/ }))
  await view.post('aggiornamento.passo', { label: 'Scarico la versione 4.1.0', status: 'ok' })
  await view.post('aggiornamento.passo', { label: 'Riallineo le CLI', status: 'running' })
  assert.ok(view.find({ text: 'Fatto: Scarico la versione 4.1.0' }))
  assert.ok(view.find({ text: 'In corso: Riallineo le CLI' }))
  const done: UpdateRun = { ok: true, sentence: 'Il motore è aggiornato alla versione 4.1.0.', steps: [] }
  await view.post('aggiornamento.fine', done)
  assert.ok(view.find({ text: /Il motore è aggiornato alla versione 4.1.0/ }))
  assert.equal(view.find({ type: 'Spinner', label: /Aggiorno il motore/ }), null, 'il giro è finito')
  await view.unmount()
})

test('un aggiornamento che non riesce dice la frase del motore e cosa fare', async () => {
  const host = mockHost({
    requests: {
      'stato.get': statoOk,
      'aggiornamenti.get': aggiornamentiNuovo,
      'aggiornamento.avvia': { ok: true }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  await view.press({ type: 'Button', text: 'Aggiorna' })
  await view.post('aggiornamento.fine', { ok: false, sentence: 'ci sono modifiche non salvate nel motore', remedy: 'Riprova tra poco.', steps: [] })
  assert.ok(view.find({ text: /L'aggiornamento non è finito/ }))
  assert.ok(view.find({ text: /ci sono modifiche non salvate nel motore/ }))
  assert.ok(view.find({ text: /Riprova tra poco/ }))
  await view.unmount()
})

test('una voce in attesa: prima Vedi cosa cambia, poi Approva', async () => {
  const seen: string[] = []
  const host = mockHost({
    requests: {
      'stato.get': statoOk,
      'aggiornamenti.get': aggiornamentiNuovo,
      'terzi.vedi': (input: ThirdInput): ThirdResult => {
        seen.push(`vedi ${input.kind} ${input.name}`)
        return { ok: true, text: '- vecchio\n+ nuovo' }
      },
      'terzi.approva': (input: ThirdInput): ThirdResult => {
        seen.push(`approva ${input.kind} ${input.name}`)
        return { ok: true, text: '' }
      }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  assert.ok(view.find({ text: 'seo-helper' }))
  assert.ok(view.find({ text: 'In attesa' }))
  assert.ok(view.find({ text: "Il suo autore l'ha ritirata, quindi non riceve più aggiornamenti." }))
  assert.equal(view.find({ type: 'Button', text: 'Approva' }), null, 'non si approva senza aver guardato')
  await view.press({ type: 'Button', text: 'Vedi cosa cambia' })
  assert.equal(view.find({ type: 'CodeView' })?.props.code, '- vecchio\n+ nuovo')
  await view.press({ type: 'Button', text: 'Approva' })
  assert.deepEqual(seen, ['vedi skill seo-helper', 'approva skill seo-helper'])
  await view.unmount()
})

test('se il motore rifiuta l approvazione lo dice, con il rimedio', async () => {
  const host = mockHost({
    requests: {
      'stato.get': statoOk,
      'aggiornamenti.get': aggiornamentiNuovo,
      'terzi.vedi': { ok: true, text: 'diff' },
      'terzi.approva': { ok: false, sentence: 'la voce non è più in attesa', remedy: 'Premi Rileggi.' }
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  await view.press({ type: 'Button', text: 'Vedi cosa cambia' })
  await view.press({ type: 'Button', text: 'Approva' })
  assert.ok(view.find({ text: /la voce non è più in attesa/ }))
  await view.unmount()
})

test('con un motore vecchio dice come aggiornare a mano, senza tracce', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'aggiornamenti.get': aggiornamentiVecchio } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Cerca aggiornamenti' })
  assert.ok(view.find({ text: /Questo motore non sa cercare aggiornamenti/ }))
  assert.ok(view.find({ text: 'nexgen update' }))
  assert.ok(view.find({ text: /Questo motore non sa ancora farlo/ }))
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('inglese: aggiornamenti mostra testi in inglese con locale en-US', async () => {
  const host = mockHost({ requests: { 'stato.get': statoOk, 'aggiornamenti.get': aggiornamentiNuovo } })
  const view = await mount(panel, { host, locale: 'en-US' })
  await view.settled()
  await view.press({ type: 'Button', text: 'Check for updates' })
  assert.ok(view.find({ text: /New engine version available: 4.1.0/ }))
  assert.ok(view.find({ type: 'Button', text: 'Update' }))
  assert.ok(view.find({ type: 'Button', text: 'Inspect changes' }))
  await view.unmount()
})
