// "NeXgen: strumenti". Un solo elenco di strumenti (i server MCP) e di skill: Orca non ripete
// più la stessa voce una volta per CLI, la ripete una volta sola con un interruttore per CLI.
import {
  atom,
  Badge,
  Box,
  Button,
  Callout,
  EmptyState,
  Heading,
  plugin,
  read,
  Row,
  set,
  Spinner,
  Stack,
  Text
} from 'orca'
import type { CliInfo, RemoveResult, SkillRow, Strumenti, ToolRow } from '../types'
import { EngineMissing } from './engine-missing'
import { clearActionNotice, Interruttori, showActionNotice, ToggleNotice } from './interruttori'
import { AddMcpSection, MissingKeysBanner } from './mcp-manage'

/** L'ultima risposta del worker; null finché non arriva. */
const data = atom<Strumenti | null>(null)
const failure = atom<string | null>(null)
const busy = atom(false)
const pendingRemove = atom<{ name: string; sentence: string } | null>(null)
const removing = atom<string | null>(null)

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
  const skills = strumenti?.skills.filter((skill) => skill.origin !== 'fuori elenco') ?? []

  return (
    <Stack gap="md">
      <Row justify="between" align="center">
        <Heading>Strumenti e skill</Heading>
        <Button
          size="xs"
          variant="ghost"
          icon="refresh"
          tooltip="Rileggi l'elenco dal motore"
          disabled={loading}
          onPress={load}
        >
          Rileggi
        </Button>
      </Row>

      {loading && !strumenti ? <Spinner label="Leggo il motore" /> : null}

      {problem ? (
        <Callout tone="danger" title="Il pannello non ha risposto">
          <Text size="xs">{problem}</Text>
          <Text size="xs">Premi Rileggi. Se non cambia, chiudi e riapri il pannello.</Text>
        </Callout>
      ) : null}

      {strumenti && !strumenti.engine.found ? <EngineMissing engine={strumenti.engine} /> : null}

      {strumenti && strumenti.engine.found ? (
        <Stack gap="md">
          <Text size="sm" muted>
            Per ogni strumento e ogni skill scegli quali CLI la usano. Un clic ti dice cosa cambia e
            aspetta il tuo sì.
          </Text>

          <ToggleNotice />

          {strumenti.error ? (
            <Callout tone="warning" title="Il motore ha risposto a metà">
              <Text size="xs">{strumenti.error}</Text>
            </Callout>
          ) : null}

          {!strumenti.switches.available && strumenti.switches.note ? (
            <Callout tone="neutral" title="Gli interruttori sono spenti">
              <Text size="xs">{strumenti.switches.note}</Text>
              <Text size="xs" muted>
                L'elenco si legge lo stesso. Aggiorna il motore dal pannello Stato per poterli usare.
              </Text>
            </Callout>
          ) : null}

          <Stack gap="sm">
            <Text size="sm" weight="semibold">
              Strumenti
            </Text>
            <MissingKeysBanner missingKeys={strumenti.missingKeys} />
            <AddMcpSection clis={strumenti.clis} available={strumenti.switches.available} reload={load} />
            {strumenti.rows.length === 0 ? (
              <EmptyState
                title="Nessuno strumento"
                description="Il motore non ne ha elencati. Apri un terminale e lancia nexgen mcp plan per vedere perché."
                icon="plug"
              />
            ) : (
              strumenti.rows.map((row) => (
                <ToolCard key={row.name} row={row} clis={strumenti.clis} available={strumenti.switches.available} />
              ))
            )}
            {strumenti.trials.length > 0 ? (
              <Text size="xs" muted>
                {`In prova su questa macchina: ${strumenti.trials.join(', ')}.`}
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

          <Stack gap="sm">
            <Text size="sm" weight="semibold">
              Skill
            </Text>
            <Text size="xs" muted>
              Aggiungere o togliere skill dal pannello non è ancora disponibile: il motore gestisce solo gli interruttori per CLI (le dichiarazioni stanno in skills.manifest.yaml).
            </Text>
            {skills.length === 0 ? (
              <EmptyState
                title="Nessuna skill"
                description="Il motore non ne ha dichiarate. Dichiarale in skills.manifest.yaml, poi lancia nexgen sync."
                icon="puzzle"
              />
            ) : (
              skills.map((skill) => (
                <SkillCard key={skill.name} skill={skill} clis={strumenti.clis} available={strumenti.switches.available} />
              ))
            )}
            {outside.length > 0 ? (
              <Text size="xs" muted>
                {`Queste skill non sono nell'elenco del motore, quindi le CLI non le ricevono: ${outside
                  .map((skill) => skill.name)
                  .join(', ')}.`}
              </Text>
            ) : null}
          </Stack>
        </Stack>
      ) : null}
    </Stack>
  )
}

async function askRemove(name: string): Promise<void> {
  clearActionNotice()
  set(pendingRemove, null)
  set(removing, name)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.remove.dry', { name }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = { ok: false, sentence: error instanceof Error ? error.message : String(error), remedy: 'Chiudi e riapri il pannello.' }
  }
  set(removing, null)
  if (answer.ok) set(pendingRemove, { name, sentence: answer.sentence })
  else showActionNotice(answer)
}

async function confirmRemove(name: string): Promise<void> {
  set(pendingRemove, null)
  set(removing, name)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.remove.apply', { name }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = { ok: false, sentence: error instanceof Error ? error.message : String(error), remedy: 'Chiudi e riapri il pannello.' }
  }
  set(removing, null)
  showActionNotice(answer)
  if (answer.ok) await load()
}

function ToolCard({ row, clis, available }: { row: ToolRow; clis: readonly CliInfo[]; available: boolean }) {
  const waiting = read(pendingRemove)
  const busyName = read(removing)
  const mine = waiting?.name === row.name ? waiting : null
  const disabled = !available || !row.removable || busyName !== null || waiting !== null
  return (
    <Box background="card" border radius="md" padding="sm">
      <Stack gap="xs">
        <Row justify="between" align="center" gap="xs" wrap>
          <Row gap="xs" align="center" wrap>
            <Text weight="semibold">{row.name}</Text>
            {row.note?.startsWith('serve ') ? (
              <Badge tone="warning">{`aspetta ${row.note.slice(6)}`}</Badge>
            ) : null}
            {row.note?.startsWith('in prova') ? <Badge tone="accent">in prova</Badge> : null}
          </Row>
          <Button
            key={`remove:${row.name}`}
            size="xs"
            variant="ghost"
            tone="danger"
            icon="delete"
            tooltip={row.removeReason ?? `Togli ${row.name}`}
            disabled={disabled}
            onPress={() => {
              void askRemove(row.name)
            }}
          >
            Togli
          </Button>
        </Row>
        {!row.removable && row.removeReason ? (
          <Text size="xs" muted>
            {row.removeReason}
          </Text>
        ) : null}
        {busyName === row.name ? (
          <Text size="xs" muted>
            Chiedo al motore…
          </Text>
        ) : null}
        {mine ? (
          <Box background="muted" radius="md" padding="sm" border="danger">
            <Stack gap="xs">
              <Text size="sm">{mine.sentence}</Text>
              <Row gap="xs">
                <Button size="xs" tone="danger" onPress={() => confirmRemove(row.name)}>
                  Sì, togli
                </Button>
                <Button size="xs" variant="ghost" onPress={() => set(pendingRemove, null)}>
                  Annulla
                </Button>
              </Row>
            </Stack>
          </Box>
        ) : null}
        <Interruttori kind="mcp" name={row.name} clis={clis} cells={row.cells} available={available} reload={load} />
      </Stack>
    </Box>
  )
}

function SkillCard({ skill, clis, available }: { skill: SkillRow; clis: readonly CliInfo[]; available: boolean }) {
  return (
    <Box background="card" border radius="md" padding="sm">
      <Stack gap="xs">
        <Row justify="between" align="center" gap="xs" wrap>
          <Text weight="semibold">{skill.name}</Text>
          {skill.state !== 'pronta' ? <Badge tone="warning">{skill.state}</Badge> : null}
        </Row>
        <Text size="xs" muted>
          {`Viene da: ${skill.origin}. ${skill.mode === 'sempre' ? 'Sempre a disposizione.' : 'La CLI la usa quando serve.'}`}
        </Text>
        {skill.cells ? (
          <Interruttori kind="skill" name={skill.name} clis={clis} cells={skill.cells} available={available} reload={load} />
        ) : (
          <Text size="xs" muted>
            Questo motore non dice per quali CLI è accesa.
          </Text>
        )}
      </Stack>
    </Box>
  )
}
