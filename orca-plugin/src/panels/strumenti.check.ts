// `orca plugin check` rende il pannello una volta per scenario. `reale` non fornisce risposte:
// il worker gira davvero e legge il motore installato su questa macchina.
import { defineCheck } from 'orca/testing'
import { strumentiAssente, strumentiConGateway, strumentiOk, strumentiVecchio } from './fixtures'

export default defineCheck({
  elenco: { requests: { 'strumenti.get': strumentiOk } },
  gateway: { requests: { 'strumenti.get': strumentiConGateway } },
  'motore-vecchio': { requests: { 'strumenti.get': strumentiVecchio } },
  'motore-assente': { requests: { 'strumenti.get': strumentiAssente } },
  reale: {}
})
