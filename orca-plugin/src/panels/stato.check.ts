// `orca plugin check` rende il pannello una volta per scenario. `reale` non fornisce risposte:
// il worker gira davvero e legge il motore installato su questa macchina.
import { defineCheck } from 'orca/testing'
import { statoAssente, statoOk } from './fixtures'

export default defineCheck({
  allineato: { requests: { 'stato.get': statoOk } },
  'motore-assente': { requests: { 'stato.get': statoAssente } },
  reale: {}
})
