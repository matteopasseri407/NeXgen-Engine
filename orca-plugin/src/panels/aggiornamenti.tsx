// La sezione "Aggiornamenti" del pannello Stato: il motore, e le skill e gli strumenti di
// terzi. Il pannello chiede e racconta; cosa si aggiorna e come lo decide il motore.
import {
  atom,
  Badge,
  Button,
  Callout,
  Code,
  CodeView,
  plugin,
  read,
  Row,
  set,
  Spinner,
  Stack,
  Text,
  update
} from 'orca'
import type { PanelContext } from 'orca'
import type { Aggiornamenti as Data, Checked, ThirdCheck, ThirdItem, ThirdResult, UpdateRun, UpdateStart, UpdateStep } from '../types'

const data = atom<Data | null>(null)
const loading = atom(false)
/** Il motore si sta aggiornando, e i passi fatti finora. */
const running = atom(false)
const steps = atom<UpdateStep[]>([])
const outcome = atom<UpdateRun | null>(null)
/** Per ogni voce di terzi: il testo di "cosa cambia" già visto, o l'errore. */
const seen = atom<Record<string, ThirdResult>>({})
const approved = atom<Record<string, ThirdResult>>({})
const working = atom<string | null>(null)

const keyOf = (item: ThirdItem): string => `${item.kind}:${item.name}`

export async function loadAggiornamenti(): Promise<void> {
  set(loading, true)
  try {
    set(data, await plugin.request('aggiornamenti.get', undefined, { timeoutMs: 120_000 }))
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    const down: Checked<never> = { ok: false, message, outdated: false }
    set(data, { engine: down, skills: down, mcp: down })
  } finally {
    set(loading, false)
  }
}

/** Ascolta i passi dell'aggiornamento mentre il motore lavora, e la sua fine. */
export function listenAggiornamenti(ctx: PanelContext): void {
  ctx.subscriptions.push(
    plugin.on('aggiornamento.passo', (step) => {
      update(steps, (list) => [...list, step])
    }),
    plugin.on('aggiornamento.fine', (run) => {
      set(outcome, run)
      set(running, false)
      void loadAggiornamenti()
    })
  )
}

async function startUpdate(): Promise<void> {
  set(steps, [])
  set(outcome, null)
  set(running, true)
  let started: UpdateStart
  try {
    started = await plugin.request('aggiornamento.avvia', undefined, { timeoutMs: 30_000 })
  } catch (error) {
    started = {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: 'Chiudi e riapri il pannello, poi guarda la versione qui sopra.'
    }
  }
  // Se è partito, la fine arriva con l'evento `aggiornamento.fine`.
  if (!started.ok) {
    set(outcome, { ok: false, sentence: started.sentence, remedy: started.remedy, steps: [] })
    set(running, false)
  }
}

async function look(item: ThirdItem): Promise<void> {
  set(working, keyOf(item))
  let answer: ThirdResult
  try {
    answer = await plugin.request('terzi.vedi', { kind: item.kind, name: item.name }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = { ok: false, sentence: error instanceof Error ? error.message : String(error), remedy: 'Chiudi e riapri il pannello.' }
  }
  update(seen, (all) => ({ ...all, [keyOf(item)]: answer }))
  set(working, null)
}

async function approve(item: ThirdItem): Promise<void> {
  set(working, keyOf(item))
  let answer: ThirdResult
  try {
    answer = await plugin.request('terzi.approva', { kind: item.kind, name: item.name }, { timeoutMs: 120_000 })
  } catch (error) {
    answer = { ok: false, sentence: error instanceof Error ? error.message : String(error), remedy: 'Chiudi e riapri il pannello.' }
  }
  update(approved, (all) => ({ ...all, [keyOf(item)]: answer }))
  set(working, null)
  if (answer.ok) await loadAggiornamenti()
}

export function Aggiornamenti() {
  const current = read(data)
  const checking = read(loading)
  return (
    <Stack gap="sm">
      <Text size="sm" weight="semibold">
        Aggiornamenti
      </Text>
      {checking && !current ? <Spinner label="Cerco aggiornamenti" /> : null}
      {current ? (
        <Stack gap="md">
          <Motore check={current.engine} />
          <Terzi skills={current.skills} mcp={current.mcp} />
        </Stack>
      ) : null}
    </Stack>
  )
}

function Motore({ check }: { check: Data['engine'] }) {
  const isRunning = read(running)
  const done = read(outcome)
  const list = read(steps)
  return (
    <Stack gap="xs">
      {!check.ok ? (
        check.outdated ? (
          <Callout tone="neutral" title="Questo motore non sa cercare aggiornamenti">
            <Stack gap="xs">
              <Text size="xs">Aggiornalo a mano: lancia questo comando in un terminale.</Text>
              <Code>nexgen update</Code>
            </Stack>
          </Callout>
        ) : (
          <Callout tone="warning" title="Non riesco a controllare il motore">
            <Text size="xs">{check.message}</Text>
            <Text size="xs">Premi Rileggi tra poco. Se non cambia, controlla di essere in rete.</Text>
          </Callout>
        )
      ) : check.value.available ? (
        <Callout tone="accent" title={`C'è una versione nuova del motore${check.value.latest ? `: ${check.value.latest}` : ''}`}>
          <Stack gap="xs">
            <Text size="xs">
              {check.value.current ? `Su questa macchina c'è la ${check.value.current}.` : 'Non so quale versione c\'è qui.'}
            </Text>
            {check.value.notes.map((line) => (
              <Text key={line} size="xs" muted>
                {line}
              </Text>
            ))}
            <Row>
              <Button size="xs" tone="accent" disabled={isRunning} onPress={startUpdate}>
                Aggiorna
              </Button>
            </Row>
          </Stack>
        </Callout>
      ) : (
        <Text size="sm">{`Il motore è all'ultima versione${check.value.current ? `: ${check.value.current}` : ''}.`}</Text>
      )}

      {isRunning ? <Spinner label="Aggiorno il motore. Non chiudere Orca finché non finisce." /> : null}
      {list.length > 0 ? (
        <Stack gap="xs">
          {list.map((step, index) => (
            <Text key={`${index}:${step.label}`} size="xs" tone={step.status === 'failed' ? 'danger' : step.status === 'ok' ? 'success' : 'neutral'} muted={step.status === 'running'}>
              {`${step.status === 'ok' ? 'Fatto' : step.status === 'failed' ? 'Non riuscito' : 'In corso'}: ${step.label}`}
            </Text>
          ))}
        </Stack>
      ) : null}
      {done ? (
        <Callout tone={done.ok ? 'success' : 'danger'} title={done.ok ? 'Aggiornamento finito' : "L'aggiornamento non è finito"}>
          <Text size="xs">{done.sentence}</Text>
          {!done.ok ? <Text size="xs">{done.remedy}</Text> : null}
        </Callout>
      ) : null}
    </Stack>
  )
}

const STATE_WORD: Record<ThirdItem['state'], string> = {
  ready: 'Pronta',
  waiting: 'In attesa',
  retired: 'Ritirata'
}

function Terzi({ skills, mcp }: { skills: Data['skills']; mcp: Data['mcp'] }) {
  const open = [...(skills.ok ? skills.value.items : []), ...(mcp.ok ? mcp.value.items : [])]
  const upToDate = (skills.ok ? skills.value.unchanged : 0) + (mcp.ok ? mcp.value.unchanged : 0)
  const total = open.length + upToDate
  const down = [
    !skills.ok ? { what: 'le skill', check: skills } : null,
    !mcp.ok ? { what: 'gli strumenti', check: mcp } : null
  ].filter((entry): entry is { what: string; check: Extract<Checked<ThirdCheck>, { ok: false }> } => entry !== null)
  return (
    <Stack gap="xs">
      <Text size="sm" weight="medium">
        Skill e strumenti di terzi
      </Text>
      {down.map(({ what, check }) => (
        <Callout key={what} tone="neutral" title={`Non riesco a controllare ${what} di terzi`}>
          <Text size="xs">
            {check.outdated ? 'Questo motore non sa ancora farlo. Aggiornalo qui sopra, poi premi Rileggi.' : check.message}
          </Text>
        </Callout>
      ))}
      {down.length < 2 && total === 0 ? (
        <Text size="xs" muted>
          Non ci sono skill o strumenti di terzi su questa macchina.
        </Text>
      ) : null}
      {total > 0 ? (
        <Text size="xs" muted>
          {open.length === 0
            ? `Tutto aggiornato: ${upToDate} ${upToDate === 1 ? 'voce' : 'voci'}.`
            : `${upToDate} già aggiornate, ${open.length} da guardare.`}
        </Text>
      ) : null}
      {open.map((item) => (
        <ThirdCard key={keyOf(item)} item={item} />
      ))}
    </Stack>
  )
}

function ThirdCard({ item }: { item: ThirdItem }) {
  const key = keyOf(item)
  const look_ = read(seen)[key]
  const result = read(approved)[key]
  const busy = read(working)
  return (
    <Stack gap="xs">
      <Row justify="between" align="center" gap="xs" wrap>
        <Text weight="semibold">{item.name}</Text>
        <Badge tone={item.state === 'waiting' ? 'warning' : 'neutral'}>{STATE_WORD[item.state]}</Badge>
      </Row>
      {item.reason ? (
        <Text size="xs" muted>
          {item.reason}
        </Text>
      ) : null}
      {item.state === 'retired' ? (
        <Text size="xs" muted>
          Il suo autore l'ha ritirata, quindi non riceve più aggiornamenti.
        </Text>
      ) : null}
      {item.state === 'ready' ? (
        <Text size="xs" muted>
          Si aggiorna da sola al prossimo giro, oppure subito con nexgen {item.kind === 'skill' ? 'skills' : 'mcp'} update.
        </Text>
      ) : null}
      {item.state === 'waiting' ? (
        <Stack gap="xs">
          <Row gap="xs">
            <Button size="xs" variant="outline" disabled={busy !== null} onPress={() => look(item)}>
              Vedi cosa cambia
            </Button>
            {look_ && look_.ok && item.approvable ? (
              <Button size="xs" tone="accent" disabled={busy !== null} onPress={() => approve(item)}>
                Approva
              </Button>
            ) : null}
          </Row>
          {busy === key ? <Spinner label="Aspetto il motore" /> : null}
          {look_ && look_.ok ? (
            <CodeView code={look_.text.split('\n').slice(0, 60).join('\n') || 'Il motore non ha scritto niente.'} label={`Cosa cambia in ${item.name}`} maxHeight="md" wrap />
          ) : null}
          {look_ && !look_.ok ? (
            <Callout tone="danger" title="Non riesco a mostrare cosa cambia">
              <Text size="xs">{look_.sentence}</Text>
              <Text size="xs">{look_.remedy}</Text>
            </Callout>
          ) : null}
          {result && !result.ok ? (
            <Callout tone="danger" title="Non è stata approvata">
              <Text size="xs">{result.sentence}</Text>
              <Text size="xs">{result.remedy}</Text>
            </Callout>
          ) : null}
        </Stack>
      ) : null}
    </Stack>
  )
}
