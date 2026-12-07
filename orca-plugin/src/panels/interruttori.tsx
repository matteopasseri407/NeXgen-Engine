// Gli interruttori di "Strumenti e skill": una voce, le CLI servite, un clic per ognuna.
import { atom, Badge, Box, Button, Callout, Code, env, plugin, read, Row, set, Stack, Switch, Text } from 'orca'
import { DEFAULT_CLIS } from '../clis'
import { langOf, pick } from '../i18n'
import type { CliInfo, CliKey, CliState, ToggleInput, ToggleResult } from '../types'

type Pending = { input: ToggleInput; sentence: string }
type Notice = { ok: boolean; sentence: string; remedy: string | null; needsSync: boolean; applied?: boolean; reason?: string | null }

const pending = atom<Pending | null>(null)
const notice = atom<Notice | null>(null)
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

function keyOf(kind: string, name: string): string {
  return `${kind}:${name}`
}

async function ask(input: ToggleInput, method: 'interruttore.prova' | 'interruttore.applica'): Promise<ToggleResult> {
  const lang = langOf(env.locale)
  try {
    return await plugin.request(method, { ...input, locale: env.locale }, { timeoutMs: 90_000 })
  } catch (error) {
    return {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: pick(lang, 'Il plugin non ha risposto. Chiudi e riapri il pannello.', 'The plugin did not answer. Close and reopen the panel.')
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
  showActionNotice(answer)
  if (answer.ok) await reload()
}

/** L'esito dell'ultima azione, in cima al pannello. */
export function ToggleNotice() {
  const current = read(notice)
  if (!current) return null
  const lang = langOf(env.locale)
  return (
    <Callout
      tone={current.ok ? 'success' : 'danger'}
      title={current.ok ? pick(lang, 'Fatto', 'Done') : pick(lang, 'Non è andata', 'Failed')}
    >
      <Stack gap="xs">
        <Text size="sm">{current.sentence}</Text>
        {current.remedy ? <Text size="xs">{current.remedy}</Text> : null}
        {current.applied && !current.needsSync ? (
          <Text size="xs" muted>
            {pick(lang, "Il motore l'ha già allineato su questa macchina: non serve altro.", 'The engine already aligned this machine: nothing else needed.')}
          </Text>
        ) : null}
        {current.needsSync ? (
          <Stack gap="xs">
            {current.reason ? (
              <Text size="xs" muted>
                {pick(lang, `Non è ancora allineato: ${current.reason}`, `Not aligned yet: ${current.reason}`)}
              </Text>
            ) : null}
            <Text size="xs" muted>
              {pick(
                lang,
                'Le CLI se ne accorgono al prossimo allineamento. Per averlo subito, lancia in un terminale:',
                'CLIs will see it on the next alignment. To apply now, run in a terminal:'
              )}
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
  available: boolean
  reload: () => Promise<void>
}

/** Le CLI di una voce, ognuna con il suo interruttore. */
export function Interruttori({ kind, name, clis, cells, available, reload }: Props) {
  const lang = langOf(env.locale)
  const waiting = read(pending)
  const busy = read(working)
  const mine = waiting && waiting.input.kind === kind && waiting.input.name === name ? waiting : null
  const list = clis.length > 0 ? clis : DEFAULT_CLIS
  const requestLabel = pick(lang, 'a richiesta', 'on demand')
  return (
    <Stack gap="xs">
      {list.map(({ key, label }) => {
        const state = cells[key] ?? 'off'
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
            {state === 'request' ? <Badge>{requestLabel}</Badge> : null}
          </Row>
        )
      })}
      {busy === keyOf(kind, name) ? (
        <Text size="xs" muted>
          {pick(lang, 'Chiedo al motore…', 'Asking the engine…')}
        </Text>
      ) : null}
      {mine ? (
        <Box background="muted" radius="md" padding="sm" border="accent">
          <Stack gap="xs">
            <Text size="sm">{mine.sentence}</Text>
            <Row gap="xs">
              <Button size="xs" tone="accent" onPress={() => confirm(reload)}>
                {mine.input.on ? pick(lang, 'Sì, accendi', 'Yes, turn on') : pick(lang, 'Sì, spegni', 'Yes, turn off')}
              </Button>
              <Button size="xs" variant="ghost" onPress={() => set(pending, null)}>
                {pick(lang, 'Annulla', 'Cancel')}
              </Button>
            </Row>
          </Stack>
        </Box>
      ) : null}
    </Stack>
  )
}
