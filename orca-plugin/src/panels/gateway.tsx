// lazy-mcp aperto: per ogni server dietro il gateway a cosa serve, quanto si usa su questa
// macchina, cosa gli manca (per nome) e i suoi strumenti, se il gateway li ha già letti. Più
// l'interruttore che lo monta direttamente, con anteprima e conferma. Da qui non si toglie niente da solo.
import { atom, Badge, Box, Button, Checkbox, env, plugin, read, Row, set, Spinner, Stack, Text } from 'orca'
import { langOf, pick } from '../i18n'
import type { Lang } from '../i18n'
import type { Gateway, GatewayServer, RemoveResult, ToolRow } from '../types'
import { clearActionNotice, showActionNotice } from './interruttori'

type Exposure = 'eager' | 'lazy'

const expanded = atom(false)
const inside = atom<Gateway | null>(null)
const reading = atom(false)
const waiting = atom<{ name: string; exposure: Exposure; sentence: string } | null>(null)
const moving = atom<string | null>(null)

/** I server che il motore non lascia spostare: il gateway stesso e la memoria di ogni sessione. */
const ALWAYS_DIRECT = ['lazy-mcp', 'vault-library']

/** Dietro il gateway per almeno una CLI. */
export function behindGateway(row: ToolRow): boolean {
  return row.name !== 'lazy-mcp' && Object.values(row.cells).includes('request')
}

/** Un server montato direttamente che si può rimettere dietro il gateway. */
export function canGoBehind(row: ToolRow): boolean {
  const mounted = Object.values(row.cells).includes('on')
  return mounted && !ALWAYS_DIRECT.includes(row.name) && !row.note?.startsWith('in prova')
}

function refusal(error: unknown, lang: Lang): RemoveResult {
  return {
    ok: false,
    sentence: error instanceof Error ? error.message : String(error),
    remedy: pick(lang, 'Chiudi e riapri il pannello.', 'Close and reopen the panel.')
  }
}

async function readInside(fresh: boolean): Promise<void> {
  set(reading, true)
  try {
    set(inside, await plugin.request('gateway.get', { locale: env.locale, fresh }, { timeoutMs: 90_000 }))
  } catch (error) {
    set(inside, { ok: false, message: error instanceof Error ? error.message : String(error) })
  } finally {
    set(reading, false)
  }
}

/** Quando l'elenco si rilegge, un gruppo aperto si rilegge con lui. */
export async function refreshInside(fresh = false): Promise<void> {
  if (read(expanded)) await readInside(fresh)
}

async function toggleGroup(): Promise<void> {
  const next = !read(expanded)
  set(expanded, next)
  if (next) await readInside(false)
}

async function askMove(name: string, exposure: Exposure): Promise<void> {
  const lang = langOf(env.locale)
  clearActionNotice()
  set(waiting, null)
  set(moving, name)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.exposure.dry', { name, exposure, locale: env.locale }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = refusal(error, lang)
  }
  set(moving, null)
  if (answer.ok && answer.changed) set(waiting, { name, exposure, sentence: answer.sentence })
  else showActionNotice(answer)
}

async function confirmMove(reload: () => Promise<void>): Promise<void> {
  const lang = langOf(env.locale)
  const move = read(waiting)
  if (!move) return
  set(waiting, null)
  set(moving, move.name)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.exposure.apply', { name: move.name, exposure: move.exposure, locale: env.locale }, { timeoutMs: 90_000 })
  } catch (error) {
    answer = refusal(error, lang)
  }
  set(moving, null)
  showActionNotice(answer)
  if (answer.ok) await reload()
}

/** Il bottone che apre il gruppo e la riga che dice da dove vengono i numeri. */
export function GatewayHeader({ size }: { size: number }) {
  const lang = langOf(env.locale)
  const open = read(expanded)
  const data = read(inside)
  return (
    <Stack gap="xs">
      <Row>
        <Button key="gateway:open" size="xs" variant="outline" onPress={toggleGroup}>
          {open
            ? pick(lang, 'Chiudi lazy-mcp', 'Close lazy-mcp')
            : pick(lang, `Guarda dentro lazy-mcp (${size} server)`, `Look inside lazy-mcp (${size} servers)`)}
        </Button>
      </Row>
      {open && read(reading) ? <Spinner label={pick(lang, 'Leggo il registro', 'Reading the log')} /> : null}
      {open && data && !data.ok ? <Text size="xs">{data.message}</Text> : null}
      {open && data?.ok ? (
        <Text size="xs" muted>
          {data.since
            ? pick(
                lang,
                `Le chiamate contano solo questa macchina, dal registro del gateway iniziato il ${data.since}.`,
                `Calls count this machine only, from the gateway log started on ${data.since}.`
              )
            : pick(lang, "Su questa macchina non c'è ancora un registro: l'uso non si sa.", 'No log on this machine yet: use is unknown.')}
        </Text>
      ) : null}
    </Stack>
  )
}

/** Se il gruppo è aperto, e le voci nell'ordine del motore (le più usate prima). */
export function openRows(rows: readonly ToolRow[]): ToolRow[] {
  if (!read(expanded)) return []
  const data = read(inside)
  const order = data?.ok ? data.servers.map((server) => server.name) : []
  const place = (row: ToolRow) => (order.includes(row.name) ? order.indexOf(row.name) : order.length)
  return [...rows].sort((a, b) => place(a) - place(b))
}

function useText(server: GatewayServer, since: string | null, lang: Lang): string {
  if (server.calls === null) return pick(lang, 'Uso sconosciuto.', 'Use unknown.')
  if (server.calls > 0) {
    return pick(lang, `Chiamate: ${server.calls}, ultima il ${server.lastUsed}.`, `Calls: ${server.calls}, last on ${server.lastUsed}.`)
  }
  const never = pick(lang, `Mai usato su questa macchina dal ${since}`, `Never used on this machine since ${since}`)
  const loads = server.loads ? pick(lang, `, caricamenti: ${server.loads}`, `, loads: ${server.loads}`) : ''
  return `${never}${loads}.`
}

function toolsText(server: GatewayServer, lang: Lang): string {
  const names = server.tools.join(', ')
  if (server.toolsSource === 'listed') return pick(lang, `Strumenti (${server.tools.length}): ${names}`, `Tools (${server.tools.length}): ${names}`)
  if (server.toolsSource === 'used') return pick(lang, `Strumenti già usati qui, elenco parziale: ${names}`, `Tools used here, partial list: ${names}`)
  return pick(lang, 'Strumenti non ancora noti: compaiono dopo che il gateway li ha letti.', 'Tools not known yet: they appear once the gateway has listed them.')
}

/** Quello che il motore sa di un server dietro il gateway. */
export function ServerFacts({ name }: { name: string }) {
  const lang = langOf(env.locale)
  const data = read(inside)
  const server = data?.ok ? data.servers.find((item) => item.name === name) : undefined
  if (!data?.ok || !server) return null
  return (
    <Stack gap="xs">
      {server.purpose ? <Text size="xs">{server.purpose}</Text> : null}
      <Text size="xs" muted>
        {useText(server, data.since, lang)}
      </Text>
      {server.missingEnv.length > 0 ? (
        <Row gap="xs" wrap>
          {server.missingEnv.map((variable) => (
            <Badge key={variable} tone="warning">
              {pick(lang, `manca ${variable}`, `missing ${variable}`)}
            </Badge>
          ))}
        </Row>
      ) : null}
      {server.directClis.length > 0 ? (
        <Text size="xs" muted>
          {pick(
            lang,
            `Diretto in ${server.directClis.join(', ')}: lì le chiamate non si contano.`,
            `Direct in ${server.directClis.join(', ')}: calls there are not counted.`
          )}
        </Text>
      ) : null}
      <Text size="xs" muted>
        {toolsText(server, lang)}
      </Text>
    </Stack>
  )
}

/** L'interruttore «senza gateway» di un server già dichiarato. */
export function DirectSwitch({
  name,
  direct,
  available,
  reload
}: {
  name: string
  direct: boolean
  available: boolean
  reload: () => Promise<void>
}) {
  const lang = langOf(env.locale)
  const move = read(waiting)
  const busyName = read(moving)
  const mine = move?.name === name ? move : null
  return (
    <Stack gap="xs">
      <Checkbox
        key={`eager:${name}`}
        label={pick(lang, 'Carica sempre direttamente (senza gateway)', 'Always mount directly (skip gateway)')}
        checked={direct}
        disabled={!available || busyName !== null || move !== null}
        onChange={(checked) => {
          void askMove(name, checked ? 'eager' : 'lazy')
        }}
      />
      {busyName === name ? (
        <Text size="xs" muted>
          {pick(lang, 'Chiedo al motore…', 'Asking the engine…')}
        </Text>
      ) : null}
      {mine ? (
        <Box background="muted" radius="md" padding="sm" border="accent">
          <Stack gap="xs">
            <Text size="sm">{mine.sentence}</Text>
            <Row gap="xs">
              <Button key={`eager:confirm:${name}`} size="xs" tone="accent" onPress={() => confirmMove(reload)}>
                {mine.exposure === 'eager'
                  ? pick(lang, 'Sì, montalo diretto', 'Yes, mount directly')
                  : pick(lang, 'Sì, dietro il gateway', 'Yes, behind the gateway')}
              </Button>
              <Button size="xs" variant="ghost" onPress={() => set(waiting, null)}>
                {pick(lang, 'Annulla', 'Cancel')}
              </Button>
            </Row>
          </Stack>
        </Box>
      ) : null}
    </Stack>
  )
}
