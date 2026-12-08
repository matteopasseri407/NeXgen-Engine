// I nomi che arrivano dal motore, il percorso di nexgen e l'elenco dei comandi.
import { assert, test } from 'orca/testing'
import { readFileSync } from 'node:fs'
import { argumentsAreSafe, COMMAND_LINES, COMMANDS, isEngineFile, safeCli, safeName } from './commands'

test('un nome di server o skill vale solo con lettere, cifre, punto, trattino e trattino basso', () => {
  for (const good of ['firecrawl', 'vault-library', 'agent_layer.sync', 'a1', 'Skill-2']) {
    assert.equal(safeName(good), good)
  }
  const bad = ['', ' ', 'a b', 'a;b', 'a&b', '$(x)', '`x`', '../x', 'a/b', 'a\\b', '-x', '--cli', 'città', 'a\nb', 'x'.repeat(65)]
  for (const name of bad) assert.equal(safeName(name), null, JSON.stringify(name))
  assert.equal(safeName(42), null)
  assert.equal(safeName(null), null)
})

test('la CLI accetta chiavi valide dinamiche e rifiuta caratteri non sicuri', () => {
  assert.equal(safeCli('codex'), 'codex')
  assert.equal(safeCli('openclaw'), 'openclaw')
  assert.equal(safeCli('dsh'), 'dsh')
  assert.equal(safeCli('Codex'), null)
  assert.equal(safeCli('codex;ls'), null)
  assert.equal(safeCli('--yes'), null)
  assert.equal(safeCli('bash', ['claude', 'codex']), null)
  assert.equal(safeCli(undefined), null)
})

test('un nome non sicuro non arriva mai in un argomento', () => {
  assert.throws(() => COMMANDS.mcpTarget.build('x; rm -rf', 'codex', true))
  assert.throws(() => COMMANDS.mcpTarget.build('firecrawl', 'Bash', true))
  assert.throws(() => COMMANDS.skillTarget.build('--yes', 'codex', false))
  assert.throws(() => COMMANDS.skillsApprove.build('a b'))
  assert.throws(() => COMMANDS.mcpShow.build('$(id)'))
  assert.throws(() => COMMANDS.mcpRemoveDry.build('a b'))
  assert.throws(() => COMMANDS.mcpRemove.build('--all'))
  assert.deepEqual(COMMANDS.mcpRemoveDry.build('firecrawl'), [
    'mcp', 'remove', 'firecrawl', '--json', '--dry-run'
  ])
  assert.deepEqual(COMMANDS.mcpRemove.build('firecrawl'), [
    'mcp', 'remove', 'firecrawl', '--json'
  ])
  assert.deepEqual(COMMANDS.secretStatus.build(), ['secret', 'status', '--json'])
  assert.deepEqual(
    COMMANDS.mcpAddDry.build({
      name: 'playwright',
      transport: 'command',
      command: 'npx',
      args: ['-y', '@playwright/mcp@latest'],
      targets: ['claude', 'codex']
    }),
    ['mcp', 'add', 'playwright', '--targets', 'claude,codex', '--command', 'npx', '--args=-y', '--args=@playwright/mcp@latest', '--json', '--dry-run']
  )
  assert.deepEqual(
    COMMANDS.mcpAdd.build({
      name: 'docs',
      transport: 'url',
      url: 'https://mcp.example.com/mcp',
      authEnv: 'DOCS_API_KEY',
      targets: ['claude'],
      eager: true
    }),
    ['mcp', 'add', 'docs', '--targets', 'claude', '--url', 'https://mcp.example.com/mcp', '--auth-env', 'DOCS_API_KEY', '--eager', '--json']
  )
  assert.throws(() =>
    COMMANDS.mcpAdd.build({ name: 'bad', transport: 'command', command: 'npx;calc', targets: ['claude'] })
  )
  assert.throws(() =>
    COMMANDS.mcpAdd.build({ name: 'bad', transport: 'url', url: 'https://a.b/?x=1&y=2', targets: ['claude'] })
  )
  assert.throws(() =>
    COMMANDS.mcpAdd.build({ name: 'bad', transport: 'url', url: 'https://user:password@a.b/mcp', targets: ['claude'] })
  )
  assert.throws(() =>
    COMMANDS.mcpAdd.build({ name: 'bad', transport: 'url', url: 'https://a.b', authEnv: 'sk-secret-value', targets: ['claude'] })
  )
  assert.deepEqual(COMMANDS.mcpTarget.build('firecrawl', 'codex', false), [
    'mcp', 'target', 'firecrawl', '--cli', 'codex', 'off', '--json'
  ])
  assert.deepEqual(COMMANDS.skillTargetDry.build('vault-save', 'claude', true), [
    'skill', 'target', 'vault-save', '--cli', 'claude', 'on', '--json', '--dry-run'
  ])
  assert.equal(argumentsAreSafe(['info', '--json']), true)
  assert.equal(argumentsAreSafe(['info', '--json; calc']), false)
  assert.equal(argumentsAreSafe(['a b']), false)
})

test('nexgenPath accetta solo un file che si chiama nexgen', () => {
  for (const ok of ['/usr/local/bin/nexgen', 'C:\\Users\\tu\\.local\\bin\\nexgen.cmd', 'C:\\x\\nexgen.exe', 'nexgen.bat']) {
    assert.equal(isEngineFile(ok, true), true, ok)
  }
  for (const no of [
    'C:\\Windows\\System32\\cmd.exe',
    '/bin/sh',
    'C:\\x\\nexgen.ps1',
    'C:\\x\\nexgen.cmd.exe',
    'C:\\x\\mynexgen.cmd',
    'C:\\x\\nexgen.cmd" & calc & "',
    'C:\\x&y\\nexgen.cmd',
    ''
  ]) {
    assert.equal(isEngineFile(no, true), false, no)
  }
  assert.equal(isEngineFile('/opt/nexgen.cmd', false), true)
  assert.equal(isEngineFile('/opt/NEXGEN', false), false)
})

test('il README elenca ogni comando che il plugin può lanciare, e solo quelli', () => {
  const readme = readFileSync(`${process.cwd()}/README.md`, 'utf8')
  const listed = readme.split(/\r?\n/).filter((line) => line.startsWith('    nexgen '))
  assert.deepEqual(
    listed.map((line) => line.trim()),
    COMMAND_LINES
  )
})

test('la versione e la guida dal telefono includono la gestione skill', () => {
  const manifest = JSON.parse(readFileSync(`${process.cwd()}/orca-plugin.json`, 'utf8'))
  const pkg = JSON.parse(readFileSync(`${process.cwd()}/package.json`, 'utf8'))
  const readme = readFileSync(`${process.cwd()}/README.md`, 'utf8')
  assert.equal(manifest.version, '0.3.2')
  assert.equal(pkg.version, manifest.version)
  assert.match(readme, /Aggiungi una skill/)
  assert.match(readme, /Togli una skill/)
  assert.match(readme, /Add a skill/)
  assert.match(readme, /Remove a skill/)
  assert.match(readme, /nuova approvazione/)
})
