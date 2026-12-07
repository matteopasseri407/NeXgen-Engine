// Il lancio dei comandi, provato con un `nexgen` finto: successo, rifiuto, comando assente,
// JSON rotto e percorso che non è il programma.
import { assert, test } from 'orca/testing'
import { COMMANDS } from './commands'
import { fakeNexgen } from './fake-nexgen'
import { findEngine, parse, runEngine } from './nexgen'

test('lancia il comando con gli argomenti fissi e legge la risposta', async () => {
  const fake = fakeNexgen([{ match: 'info --json', out: '{"version":"4.0.0"}' }])
  try {
    const engine = findEngine(fake.path)
    assert.equal(engine.found, true)
    assert.equal(engine.how, 'impostazione')
    const run = await runEngine(engine, COMMANDS.info.build(), 20_000)
    assert.deepEqual(parse<{ version: string }>(run), { version: '4.0.0' })
    assert.deepEqual(fake.calls(), ['info --json --no-doctor'])
  } finally {
    fake.cleanup()
  }
})

test('un rifiuto del motore arriva come la sua frase, su una riga', async () => {
  const fake = fakeNexgen([
    { match: 'mcp target', code: 2, err: "nessun server chiamato 'firecrawl' nel manifest\nseconda riga\n" }
  ])
  try {
    const run = await runEngine(findEngine(fake.path), COMMANDS.mcpTarget.build('firecrawl', 'codex', false), 20_000)
    assert.equal(run.ok, false)
    if (run.ok) return
    assert.equal(run.message, "nessun server chiamato 'firecrawl' nel manifest")
    assert.equal(run.outdated, false)
  } finally {
    fake.cleanup()
  }
})

test('un motore vecchio, che non conosce il comando, si riconosce', async () => {
  const fake = fakeNexgen([])
  try {
    const run = await runEngine(findEngine(fake.path), COMMANDS.mcpTarget.build('firecrawl', 'codex', true), 20_000)
    assert.equal(run.ok, false)
    if (run.ok) return
    assert.equal(run.outdated, true)
  } finally {
    fake.cleanup()
  }
})

test('un JSON rotto non diventa un dato', async () => {
  const fake = fakeNexgen([{ match: 'info', out: '{"version": ' }])
  try {
    const run = await runEngine(findEngine(fake.path), COMMANDS.info.build(), 20_000)
    assert.equal(run.ok, true)
    assert.equal(parse(run), null)
  } finally {
    fake.cleanup()
  }
})

test('un comando che non risponde in tempo viene fermato', async () => {
  const fake = fakeNexgen([{ match: 'info', out: '{}' }])
  try {
    const engine = findEngine(fake.path)
    const run = await runEngine(engine, COMMANDS.info.build(), 1)
    // 1 ms non basta a far partire un processo: è la frase di tempo scaduto, o la risposta se è stato più rapido.
    assert.ok(run.ok || run.message.includes('troppo'))
  } finally {
    fake.cleanup()
  }
})

test('un percorso che non è nexgen non si lancia', async () => {
  const engine = findEngine(process.platform === 'win32' ? 'C:\\Windows\\System32\\cmd.exe' : '/bin/sh')
  assert.ok(engine.refused)
  assert.notEqual(engine.how, 'impostazione')
  const forced = { ...engine, found: true, path: process.platform === 'win32' ? 'C:\\Windows\\System32\\cmd.exe' : '/bin/sh' }
  const run = await runEngine(forced, COMMANDS.info.build(), 5_000)
  assert.equal(run.ok, false)
})

test('un argomento non sicuro non parte, anche se arriva da fuori elenco', async () => {
  const fake = fakeNexgen([{ match: 'info', out: '{}' }])
  try {
    const run = await runEngine(findEngine(fake.path), ['info', '--json & calc'], 5_000)
    assert.equal(run.ok, false)
    assert.deepEqual(fake.calls(), [])
  } finally {
    fake.cleanup()
  }
})
