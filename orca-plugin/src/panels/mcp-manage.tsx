// Modulo corto per aggiungere un server MCP dal pannello e avviso per le chiavi mancanti.
// Non c'è mai un campo per inserire un segreto: al massimo il NOME della variabile d'ambiente,
// mentre il valore si scrive sempre alla tastiera della macchina con `nexgen-secrets set`.
import { atom, Box, Button, Callout, Checkbox, Code, Input, plugin, RadioGroup, read, Row, set, Stack, Text } from 'orca'
import type { CliInfo, McpAddInput, MissingKey, RemoveResult } from '../types'
import { clearActionNotice, showActionNotice } from './interruttori'

const open = atom(false)
const name = atom('')
const transport = atom<'command' | 'url'>('command')
const command = atom('')
const args = atom('')
const url = atom('')
const authEnv = atom('')
const selected = atom<Record<string, boolean>>({})
const eager = atom(false)
const busy = atom(false)
const preview = atom<{ input: McpAddInput; sentence: string } | null>(null)

function chosenTargets(clis: readonly CliInfo[]): string[] {
  const map = read(selected)
  return clis.filter((cli) => map[cli.key] ?? true).map((cli) => cli.key)
}

function buildInput(clis: readonly CliInfo[]): McpAddInput {
  const mode = read(transport)
  const out: McpAddInput = {
    name: read(name).trim(),
    transport: mode,
    targets: chosenTargets(clis),
    eager: read(eager)
  }
  if (mode === 'command') {
    const cmd = read(command).trim()
    const rawArgs = read(args).trim()
    if (cmd) out.command = cmd
    if (rawArgs) out.args = rawArgs
  } else {
    const httpUrl = read(url).trim()
    if (httpUrl) out.url = httpUrl
  }
  const envName = read(authEnv).trim()
  if (envName) out.authEnv = envName
  return out
}

function resetForm(): void {
  set(open, false)
  set(name, '')
  set(transport, 'command')
  set(command, '')
  set(args, '')
  set(url, '')
  set(authEnv, '')
  set(selected, {})
  set(eager, false)
  set(preview, null)
}

async function askPreview(clis: readonly CliInfo[]): Promise<void> {
  clearActionNotice()
  set(preview, null)
  set(busy, true)
  const input = buildInput(clis)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.add.dry', input, { timeoutMs: 60_000 })
  } catch (error) {
    answer = { ok: false, sentence: error instanceof Error ? error.message : String(error), remedy: 'Chiudi e riapri il pannello.' }
  }
  set(busy, false)
  if (answer.ok) set(preview, { input, sentence: answer.sentence })
  else showActionNotice(answer)
}

async function confirmAdd(reload: () => Promise<void>): Promise<void> {
  const waiting = read(preview)
  if (!waiting) return
  set(preview, null)
  set(busy, true)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.add.apply', waiting.input, { timeoutMs: 60_000 })
  } catch (error) {
    answer = { ok: false, sentence: error instanceof Error ? error.message : String(error), remedy: 'Chiudi e riapri il pannello.' }
  }
  set(busy, false)
  showActionNotice(answer)
  if (answer.ok) {
    resetForm()
    await reload()
  }
}

export function MissingKeysBanner({ missingKeys }: { missingKeys: readonly MissingKey[] }) {
  if (missingKeys.length === 0) return null
  return (
    <Callout tone="warning" title="Chiavi mancanti">
      <Stack gap="xs">
        <Text size="xs">
          Queste chiavi mancano su questa macchina. Inserisci il valore alla tastiera del computer, mai in Orca:
        </Text>
        {missingKeys.map((item) => (
          <Stack key={item.name} gap="xs">
            <Text size="xs" weight="semibold">
              {item.usedBy.length > 0 ? `${item.name} (${item.usedBy.join(', ')})` : item.name}
            </Text>
            <Code>{`nexgen-secrets set ${item.name}`}</Code>
          </Stack>
        ))}
      </Stack>
    </Callout>
  )
}

export function AddMcpSection({
  clis,
  available,
  reload
}: {
  clis: readonly CliInfo[]
  available: boolean
  reload: () => Promise<void>
}) {
  const isOpen = read(open)
  const mode = read(transport)
  const isBusy = read(busy)
  const waiting = read(preview)
  const map = read(selected)

  if (!isOpen) {
    return (
      <Row>
        <Button
          key="add-mcp:open"
          size="xs"
          variant="outline"
          icon="add"
          disabled={!available}
          onPress={() => set(open, true)}
        >
          Aggiungi server MCP
        </Button>
      </Row>
    )
  }

  return (
    <Box background="card" border radius="md" padding="sm">
      <Stack gap="xs">
        <Row justify="between" align="center">
          <Text size="sm" weight="semibold">
            Nuovo server MCP
          </Text>
          <Button key="add-mcp:close" size="xs" variant="ghost" disabled={isBusy} onPress={resetForm}>
            Chiudi
          </Button>
        </Row>
        <Input
          key="add-mcp:name"
          label="Nome"
          placeholder="es. playwright"
          value={read(name)}
          disabled={isBusy}
          onChange={(val) => {
            set(name, val)
            set(preview, null)
          }}
        />
        <RadioGroup
          key="add-mcp:transport"
          label="Tipo"
          orientation="horizontal"
          value={mode}
          disabled={isBusy}
          options={[
            { value: 'command', label: 'Comando' },
            { value: 'url', label: 'Indirizzo HTTP' }
          ]}
          onChange={(val) => {
            set(transport, val === 'url' ? 'url' : 'command')
            set(preview, null)
          }}
        />
        {mode === 'command' ? (
          <Stack gap="xs">
            <Input
              key="add-mcp:command"
              label="Comando"
              placeholder="es. npx"
              value={read(command)}
              disabled={isBusy}
              onChange={(val) => {
                set(command, val)
                set(preview, null)
              }}
            />
            <Input
              key="add-mcp:args"
              label="Argomenti (opzionale)"
              placeholder="es. -y @playwright/mcp@latest"
              value={read(args)}
              disabled={isBusy}
              onChange={(val) => {
                set(args, val)
                set(preview, null)
              }}
            />
          </Stack>
        ) : (
          <Input
            key="add-mcp:url"
            label="Indirizzo HTTP"
            placeholder="https://mcp.example.com/mcp"
            value={read(url)}
            disabled={isBusy}
            onChange={(val) => {
              set(url, val)
              set(preview, null)
            }}
          />
        )}
        <Input
          key="add-mcp:auth-env"
          label="Nome chiave richiesta (opzionale)"
          placeholder="es. FIRECRAWL_API_KEY"
          value={read(authEnv)}
          disabled={isBusy}
          onChange={(val) => {
            set(authEnv, val)
            set(preview, null)
          }}
        />
        <Text size="xs" muted>
          Solo il nome della variabile: il valore segreto si inserisce alla tastiera della macchina.
        </Text>
        <Text size="xs" weight="medium">
          Su quali CLI
        </Text>
        <Row gap="sm" wrap>
          {clis.map((cli) => (
            <Checkbox
              key={`add-mcp:cli:${cli.key}`}
              label={cli.label}
              checked={map[cli.key] ?? true}
              disabled={isBusy}
              onChange={(checked) => {
                set(selected, { ...read(selected), [cli.key]: checked })
                set(preview, null)
              }}
            />
          ))}
        </Row>
        <Checkbox
          key="add-mcp:eager"
          label="Carica sempre direttamente (senza gateway)"
          checked={read(eager)}
          disabled={isBusy}
          onChange={(checked) => {
            set(eager, checked)
            set(preview, null)
          }}
        />
        {isBusy ? (
          <Text size="xs" muted>
            Chiedo al motore…
          </Text>
        ) : null}
        {waiting ? (
          <Box background="muted" radius="md" padding="sm" border="accent">
            <Stack gap="xs">
              <Text size="sm">{waiting.sentence}</Text>
              <Row gap="xs">
                <Button key="add-mcp:confirm" size="xs" tone="accent" onPress={() => confirmAdd(reload)}>
                  Conferma e aggiungi
                </Button>
                <Button size="xs" variant="ghost" onPress={() => set(preview, null)}>
                  Annulla
                </Button>
              </Row>
            </Stack>
          </Box>
        ) : (
          <Row>
            <Button key="add-mcp:preview" size="xs" tone="accent" disabled={isBusy} onPress={() => askPreview(clis)}>
              Anteprima
            </Button>
          </Row>
        )}
      </Stack>
    </Box>
  )
}
