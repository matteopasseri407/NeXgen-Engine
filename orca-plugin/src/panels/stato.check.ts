// `orca plugin check` rende il pannello una volta per scenario. `reale` non fornisce risposte:
// il worker gira davvero e legge il motore installato su questa macchina.
import { defineCheck } from 'orca/testing'
import { aggiornamentiNuovo, aggiornamentiVecchio, orcaPiano, statoAssente, statoOk } from './fixtures'

export default defineCheck({
  allineato: {
    requests: { 'stato.get': statoOk, 'aggiornamenti.get': aggiornamentiNuovo, 'orca.get': orcaPiano }
  },
  'motore-vecchio': {
    requests: {
      'stato.get': statoOk,
      'aggiornamenti.get': aggiornamentiVecchio,
      'orca.get': { ok: false, message: 'invalid choice', outdated: true }
    }
  },
  'motore-assente': { requests: { 'stato.get': statoAssente } },
  reale: {}
})
