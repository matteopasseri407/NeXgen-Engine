// `nexgen orca plan --json` con un nexgen finto: va bene, rifiuto, comando assente, JSON rotto.
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import { fakeNexgen } from './fake-nexgen'
import type { FakeRule } from './fake-nexgen'
import * as worker from './worker'
import type { OrcaPrep } from './types'

async function ask(rules: FakeRule[]): Promise<{ result: OrcaPrep; calls: string[] }> {
  const fake = fakeNexgen(rules)
  try {
    const live = await mountWorker(worker, { host: mockHost({ settings: { nexgenPath: fake.path } }) })
    const result = (await live.request('orca.get')) as OrcaPrep
    return { result, calls: fake.calls() }
  } finally {
    fake.cleanup()
  }
}

test('legge i passi e li porta così come sono', async () => {
  const plan = { orca: {}, steps: [{ id: 'panel', status: 'todo', who: 'person', command: 'orca plugin install nexgen.panel', note: 'x' }, { id: 'team', status: 'strano', who: 'altro', command: 'nexgen team offer --run', note: '' }, { nome: 'senza id' }] }
  const { result, calls } = await ask([{ match: 'orca plan', out: JSON.stringify(plan) }])
  assert.deepEqual(calls, ['orca plan --json'])
  assert.equal(result.ok, true)
  if (!result.ok) return
  assert.equal(result.steps.length, 2, 'un passo senza id si scarta')
  assert.deepEqual(result.steps[0], { id: 'panel', status: 'todo', who: 'person', command: 'orca plugin install nexgen.panel', note: 'x' })
  assert.equal(result.steps[1]?.status, 'todo')
  assert.equal(result.steps[1]?.who, 'bot')
})

test('il rifiuto del motore arriva come la sua frase', async () => {
  const { result } = await ask([{ match: 'orca plan', code: 2, err: 'i file dei ruoli non sono validi\n' }])
  assert.deepEqual(result, { ok: false, message: 'i file dei ruoli non sono validi', outdated: false })
})

test('un motore che non ha il comando si riconosce', async () => {
  const { result } = await ask([])
  assert.equal(result.ok, false)
  if (!result.ok) assert.equal(result.outdated, true)
})

test('un JSON rotto, o senza passi, non diventa un elenco', async () => {
  for (const out of ['{"steps": ', '{"altro": 1}', '[]']) {
    const { result } = await ask([{ match: 'orca plan', out }])
    assert.equal(result.ok, false, out)
  }
})
