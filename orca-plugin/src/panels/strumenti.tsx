// "NeXgen: strumenti". Un solo elenco di server MCP e di skill: Orca non ripete più la stessa
// voce una volta per CLI, la ripete una volta sola con le CLI in colonna.
import {
  atom,
  Badge,
  Button,
  Callout,
  EmptyState,
  Heading,
  plugin,
  read,
  Row,
  Separator,
  set,
  Spinner,
  Stack,
  Table,
  Text
} from 'orca'
import type { CliState, Strumenti } from '../types'
import { EngineMissing } from './engine-missing'

/** L'ultima risposta del worker; null finché non arriva. */
const data = atom<Strumenti | null>(null)
const failure = atom<string | null>(null)
const busy = atom(false)

/** Le tre parole che il pannello usa, sempre le stesse. */
const WORD: Record<CliState, string> = { on: 'acceso', request: 'richiesta', off: '—' }

async function load(): Promise<void> {
  set(busy, true)
  try {
    const answer = await plugin.request('strumenti.get', undefined, { timeoutMs: 60_000 })
    set(data, answer)
    set(failure, null)
  } catch (error) {
    set(failure, error instanceof Error ? error.message : String(error))
  } finally {
    set(busy, false)
  }
}

export function setup(): void {
  void load()
}

export default function StrumentiPanel() {
  const strumenti = read(data)
  const problem = read(failure)
  const loading = read(busy)
  const outside = strumenti?.skills.filter((skill) => skill.origin === 'fuori elenco') ?? []

  return (
    <Stack gap="md">
      <Row justify="between" align="center">
        <Heading>Strumenti e skill</Heading>
        <Row gap="xs" align="center">
          {strumenti ? <Badge>{`${strumenti.rows.length} voci`}</Badge> : null}
          <Button
            size="xs"
            variant="ghost"
            icon="refresh"
            tooltip="Rileggi il motore"
            disabled={loading}
            onPress={load}
          >
            Aggiorna
          </Button>
        </Row>
      </Row>

      {loading && !strumenti ? <Spinner label="Leggo il motore" /> : null}

      {problem ? (
        <Callout tone="danger" title="Il pannello non ha risposto">
          <Text size="xs">{problem}</Text>
        </Callout>
      ) : null}

      {strumenti && !strumenti.engine.found ? <EngineMissing engine={strumenti.engine} /> : null}

      {strumenti && strumenti.engine.found ? (
        <Stack gap="md">
          {strumenti.error ? (
            <Callout tone="warning" title="Il motore ha risposto a metà">
              <Text size="xs">{strumenti.error}</Text>
            </Callout>
          ) : null}

          <Stack gap="xs">
            <Text size="sm" weight="medium">
              Server MCP
            </Text>
            <Text size="xs" muted>
              acceso: la CLI lo carica all'avvio, cioè è montato dentro. richiesta: lo carica solo quando
              serve. —: non previsto.
            </Text>
            {strumenti.rows.length === 0 ? (
              <EmptyState
                title="Nessun connettore"
                description="Il motore non ha restituito server: apri un terminale e lancia nexgen mcp plan."
                icon="plug"
              />
            ) : (
              <Table
                label="Server MCP e cosa ne vede ogni CLI"
                columns={[
                  { key: 'name', label: 'Voce', width: 'auto', minWidth: 'xs' },
                  { key: 'claude', label: 'Claude', width: 'xs' },
                  { key: 'codex', label: 'Codex', width: 'xs' },
                  { key: 'opencode', label: 'OpenCode', width: 'xs' },
                  { key: 'antigravity', label: 'Antigravity', width: 'xs' }
                ]}
                rows={strumenti.rows.map((row) => ({
                  key: row.name,
                  cells: {
                    name: row.name,
                    claude: WORD[row.cells.claude],
                    codex: WORD[row.cells.codex],
                    opencode: WORD[row.cells.opencode],
                    antigravity: WORD[row.cells.antigravity]
                  }
                }))}
                maxHeight="lg"
              />
            )}
            {strumenti.waitingKey.length > 0 ? (
              <Text size="xs" muted>
                {`Aspettano una chiave: ${strumenti.waitingKey.join(', ')}.`}
              </Text>
            ) : null}
            {strumenti.trials.length > 0 ? (
              <Text size="xs" muted>
                {`In prova: ${strumenti.trials.join(', ')}.`}
              </Text>
            ) : null}
          </Stack>

          {strumenti.problems.length > 0 ? (
            <Callout tone="warning" title="Il motore segnala">
              <Stack gap="xs">
                {strumenti.problems.slice(0, 3).map((line) => (
                  <Text key={line} size="xs">
                    {line}
                  </Text>
                ))}
              </Stack>
            </Callout>
          ) : null}

          <Separator />

          <Stack gap="xs">
            <Text size="sm" weight="medium">
              Skill
            </Text>
            <Text size="xs" muted>
              Il motore dice cosa sono e da dove vengono. Non dice ancora quale CLI le accende.
            </Text>
            <Table
              label="Skill dichiarate nel motore"
              columns={[
                { key: 'name', label: 'Skill', width: 'auto', minWidth: 'xs' },
                { key: 'origin', label: 'Da dove', width: 'xs', hideBelow: 'sm' },
                { key: 'mode', label: 'Modo', width: 'xs', hideBelow: 'sm' },
                { key: 'state', label: 'Stato', width: 'xs' }
              ]}
              rows={strumenti.skills.map((skill) => ({
                key: skill.name,
                cells: {
                  name: skill.name,
                  origin: skill.origin,
                  mode: skill.mode,
                  state: skill.state
                }
              }))}
              maxHeight="lg"
            />
            {outside.length > 0 ? (
              <Text size="xs" muted>
                {`Fuori elenco, quindi non replicate: ${outside.map((skill) => skill.name).join(', ')}.`}
              </Text>
            ) : null}
          </Stack>
        </Stack>
      ) : null}
    </Stack>
  )
}
