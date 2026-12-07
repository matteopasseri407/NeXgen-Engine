// Gli interruttori di "Strumenti e skill": una voce, quattro CLI, un clic per ognuna. Il clic
// non cambia niente da solo: chiede al motore cosa cambierebbe, lo dice in una frase e aspetta
// il sì. Poi esegue e lascia al pannello di rileggere l'elenco.
import { atom, Badge, Box, Button, Callout, Code, plugin, read, Row, set, Stack, Switch, Text } from 'orca'
import { DEFAULT_CLIS } from '../clis'
import type { CliInfo, CliKey, CliState, ToggleInput, ToggleResult } from '../types'

/** La domanda in attesa del sì: la frase del motore e cosa succede se si conferma. */
type Pending = { input: ToggleInput; sentence: string }
/** L'esito dell'ultima azione, in una frase, con il rimedio se è andata male. */
type Notice = { ok: boolean; sentence: string; remedy: string | null; needsSync: boolean; applied?: boolean; reason?: string | null }

const pending = atom<Pending | null>(null)
const notice = atom<Notice | null>(null)
/** La voce su cui il motore sta lavorando; blocca gli altri interruttori. */
const working = atom<string | null>(null)

export function clearActionNotice(): void {
  set(notice, null)
}

export function showActionNotice(answer: ToggleResult): void {
  if (answer.ok) {
    set(notice, {
      ok: true,
      sentence: answer.sentence,
      remedy: null,
      needsSync: answer.needsSync,
      applied: answer.applied === true,
      reason: answer.reason
    })
  } else {
    set(notice, { ok: false, sentence: answer.sentence, remedy: answer.remedy, needsSync: false })
  }
}

const WORD: Record<CliState, string | null> = { on: null, request: 'a richiesta', off: null }

function keyOf(kind: string, name: string): string {
  return `${kind}:${name}`
}

async function ask(input: ToggleInput, method: 'interruttore.prova' | 'interruttore.applica'): Promise<ToggleResult> {
  try {
    return await plugin.request(method, input, { timeoutMs: 90_000 })
  } catch (error) {
    return {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: 'Il plugin non ha risposto. Chiudi e riapri il pannello.'
    }
  }
}

/** Il clic su un interruttore: prova a vuoto, poi chiede conferma. */
export async function askToggle(input: ToggleInput): Promise<void> {
  set(notice, null)
  set(pending, null)
  set(working, keyOf(input.kind, input.name))
  const answer = await ask(input, 'interruttore.prova')
  set(working, null)
  if (!answer.ok) {
    set(notice, { ok: false, sentence: answer.sentence, remedy: answer.remedy, needsSync: false })
  } else if (!answer.changed) {
    set(notice, { ok: true, sentence: answer.sentence, remedy: null, needsSync: false })
  } else {
    set(pending, { input, sentence: answer.sentence })
  }
}

/** Il sì: lo fa davvero, poi `reload` rilegge l'elenco. */
async function confirm(reload: () => Promise<void>): Promise<void> {
  const waiting = read(pending)
  if (!waiting) return
  set(pending, null)
  set(working, keyOf(waiting.input.kind, waiting.input.name))
  const answer = await ask(waiting.input, 'interruttore.applica')
  set(working, null)
  if (answer.ok) {
    showActionNotice(answer)
    await reload()
  } else {
    showActionNotice(answer)
  }
}

/** L'esito dell'ultima azione, in cima al pannello. */
export function ToggleNotice() {
  const current = read(notice)
  if (!current) return null
  return (
    <Callout tone={current.ok ? 'success' : 'danger'} title={current.ok ? 'Fatto' : 'Non è andata'}>
      <Stack gap="xs">
        <Text size="sm">{current.sentence}</Text>
        {current.remedy ? <Text size="xs">{current.remedy}</Text> : null}
        {current.applied && !current.needsSync ? (
          <Text size="xs" muted>
            Il motore l'ha già allineato su questa macchina: non serve altro.
          </Text>
        ) : null}
        {current.needsSync ? (
          <Stack gap="xs">
            {current.reason ? (
              <Text size="xs" muted>
                {`Non è ancora allineato: ${current.reason}`}
              </Text>
            ) : null}
            <Text size="xs" muted>
              Le CLI se ne accorgono al prossimo allineamento. Per averlo subito, lancia in un terminale:
            </Text>
            <Code>nexgen sync</Code>
          </Stack>
        ) : null}
      </Stack>
    </Callout>
  )
}

type Props = {
  kind: 'mcp' | 'skill'
  name: string
  clis: readonly CliInfo[]
  cells: Record<CliKey, CliState>
  /** Falso quando il motore è troppo vecchio: gli interruttori restano spenti. */
  available: boolean
  reload: () => Promise<void>
}

/** Le CLI di una voce, ognuna con il suo interruttore. */
export function Interruttori({ kind, name, clis, cells, available, reload }: Props) {
  const waiting = read(pending)
  const busy = read(working)
  const mine = waiting && waiting.input.kind === kind && waiting.input.name === name ? waiting : null
  const list = clis.length > 0 ? clis : DEFAULT_CLIS
  return (
    <Stack gap="xs">
      {list.map(({ key, label }) => {
        const state = cells[key] ?? 'off'
        const word = WORD[state]
        return (
          <Row key={key} justify="between" align="center" gap="xs">
            <Switch
              key={`${kind}:${name}:${key}`}
              label={label}
              checked={state !== 'off'}
              disabled={!available || busy !== null || waiting !== null}
              onChange={(checked) => {
                void askToggle({ kind, name, cli: key, on: checked })
              }}
            />
            {word ? <Badge>{word}</Badge> : null}
          </Row>
        )
      })}
      {busy === keyOf(kind, name) ? (
        <Text size="xs" muted>
          Chiedo al motore…
        </Text>
      ) : null}
      {mine ? (
        <Box background="muted" radius="md" padding="sm" border="accent">
          <Stack gap="xs">
            <Text size="sm">{mine.sentence}</Text>
            <Row gap="xs">
              <Button size="xs" tone="accent" onPress={() => confirm(reload)}>
                {mine.input.on ? 'Sì, accendi' : 'Sì, spegni'}
              </Button>
              <Button size="xs" variant="ghost" onPress={() => set(pending, null)}>
                Annulla
              </Button>
            </Row>
          </Stack>
        </Box>
      ) : null}
    </Stack>
  )
}
