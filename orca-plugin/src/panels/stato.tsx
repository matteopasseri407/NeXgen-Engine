// "NeXgen: stato" / "NeXgen: status". Sola lettura: il worker chiede al motore, il pannello racconta.
import { atom, Badge, Button, Callout, env, Heading, KeyValue, plugin, read, RelativeTime, Row, set, Spinner, Stack, Text } from 'orca'
import type { PanelContext } from 'orca'
import { langOf, pick } from '../i18n'
import type { Lang } from '../i18n'
import type { Stato } from '../types'
import { Aggiornamenti, listenAggiornamenti } from './aggiornamenti'
import { EngineMissing, EngineOutdated } from './engine-missing'
import { PreparazioneOrca } from './orca-prep'

const data = atom<Stato | null>(null)
const failure = atom<string | null>(null)
const busy = atom(false)

async function loadStato(asks: { fresh?: boolean; check?: boolean } = {}): Promise<void> {
  set(busy, true)
  try {
    const answer = await plugin.request('stato.get', { locale: env.locale, ...asks }, { timeoutMs: 120_000 })
    set(data, answer)
    set(failure, null)
  } catch (error) {
    set(failure, error instanceof Error ? error.message : String(error))
  } finally {
    set(busy, false)
  }
}

export function setup(ctx: PanelContext): void {
  listenAggiornamenti(ctx)
  void loadStato()
}

export default function StatoPanel() {
  const lang = langOf(env.locale)
  const stato = read(data)
  const problem = read(failure)
  const loading = read(busy)

  return (
    <Stack gap="md">
      <Row justify="between" align="center">
        <Heading>NeXgen</Heading>
        <Row gap="xs" align="center">
          {stato?.version ? <Badge>{stato.version}</Badge> : null}
          <Button
            size="xs"
            variant="ghost"
            icon="refresh"
            tooltip={pick(lang, 'Rileggi lo stato dal motore', 'Reload status from engine')}
            disabled={loading}
            onPress={() => loadStato({ fresh: true })}
          >
            {pick(lang, 'Rileggi', 'Refresh')}
          </Button>
        </Row>
      </Row>

      {loading && !stato ? <Spinner label={pick(lang, 'Leggo il motore', 'Reading engine')} /> : null}

      {problem ? (
        <Callout tone="danger" title={pick(lang, 'Il pannello non ha risposto', 'Panel did not respond')}>
          <Text size="xs">{problem}</Text>
        </Callout>
      ) : null}

      {stato && !stato.engine.found ? <EngineMissing engine={stato.engine} /> : null}

      {stato && stato.engine.found && stato.outdated ? <EngineOutdated /> : null}

      {stato && !stato.outdated && stato.loaded === false && stato.error ? (
        <Callout tone="warning" title={pick(lang, 'Il motore non ha risposto', 'The engine did not answer')}>
          <Text size="xs">{stato.error}</Text>
          <Text size="xs">{pick(lang, 'Premi Rileggi. Se non cambia, lancia nexgen doctor in un terminale.', 'Press Refresh. If it stays, run nexgen doctor in a terminal.')}</Text>
        </Callout>
      ) : null}

      {stato && stato.engine.found && !stato.outdated && stato.loaded !== false ? (
        <Stack gap="md">
          {stato.alignment ? <Alignment stato={stato} lang={lang} /> : null}
          <Aggiornamenti />
          {stato.doctor ? <Doctor stato={stato} lang={lang} /> : null}
          {!stato.doctor && !stato.alignment ? (
            <Stack gap="xs">
              {loading ? <Spinner label={pick(lang, 'Sto leggendo', 'Reading')} /> : null}
              <Row>
                <Button size="xs" disabled={loading} onPress={() => loadStato({ check: true })}>
                  {pick(lang, 'Controlla la macchina', 'Check this machine')}
                </Button>
              </Row>
            </Stack>
          ) : null}
          {stato.error ? (
            <Callout tone="warning" title={pick(lang, 'Il motore ha risposto a metà', 'Partial engine response')}>
              <Text size="xs">{stato.error}</Text>
            </Callout>
          ) : null}
          <Connettori stato={stato} lang={lang} />
          <PreparazioneOrca />
          <Details stato={stato} lang={lang} />
        </Stack>
      ) : null}
    </Stack>
  )
}

function Alignment({ stato, lang }: { stato: Stato; lang: Lang }) {
  const alignment = stato.alignment
  if (!alignment) return null
  if (alignment.aligned) {
    return <Callout tone="success" title={pick(lang, 'Tutto è allineato', 'Everything is aligned')} />
  }
  const count = alignment.pending.length
  return (
    <Callout tone="warning" title={pick(lang, 'Qualcosa non è allineato', 'Out of sync')}>
      <Stack gap="xs">
        <Text size="xs">
          {count === 1
            ? pick(lang, 'Il motore sistemerà una cosa al prossimo allineamento.', 'The engine will fix 1 item on the next sync.')
            : pick(lang, `Il motore sistemerà ${count} cose al prossimo allineamento.`, `The engine will fix ${count} items on the next sync.`)}
        </Text>
        {count === 0 ? (
          <Text size="xs" muted>
            {pick(lang, 'Il motore vede una differenza ma non dice quale.', 'The engine sees drift without details.')}
          </Text>
        ) : null}
        {alignment.attention > 0 ? (
          <Text size="xs" muted>
            {alignment.attention === 1
              ? pick(lang, 'Una cosa da guardare.', '1 item to review.')
              : pick(lang, `${alignment.attention} cose da guardare.`, `${alignment.attention} items to review.`)}
          </Text>
        ) : null}
        <Text size="xs" muted>
          {pick(lang, 'Per vederle adesso, lancia nexgen plan in un terminale.', 'Run nexgen plan in a terminal to see details now.')}
        </Text>
      </Stack>
    </Callout>
  )
}

function Doctor({ stato, lang }: { stato: Stato; lang: Lang }) {
  const doctor = stato.doctor
  if (!doctor) return null
  return (
    <Stack gap="xs">
      <Row gap="xs" align="center" wrap>
        <Text size="sm" weight="semibold">
          {pick(lang, 'Controllo della macchina', 'Machine check')}
        </Text>
        <Badge tone={doctor.healthy ? 'success' : 'warning'}>
          {pick(lang, `${doctor.ok} a posto, ${doctor.warnings} da guardare`, `${doctor.ok} ok, ${doctor.warnings} warnings`)}
        </Badge>
        {doctor.broken > 0 ? (
          <Badge tone="danger">{pick(lang, `${doctor.broken} rotti`, `${doctor.broken} broken`)}</Badge>
        ) : null}
      </Row>
      {doctor.first?.message ? (
        <Text size="xs" muted>
          {doctor.first.message}
        </Text>
      ) : null}
      {doctor.first?.action ? (
        <Text size="xs">
          {pick(lang, 'Per sistemare:', 'To fix:')} {doctor.first.action}
        </Text>
      ) : null}
    </Stack>
  )
}

function Connettori({ stato, lang }: { stato: Stato; lang: Lang }) {
  return (
    <Stack gap="xs">
      <Text size="sm" weight="semibold">
        {pick(lang, 'Strumenti per ogni CLI', 'Tools per CLI')}
      </Text>
      {stato.perCli.map((row) => (
        <Row key={row.cli} justify="between" align="center" gap="xs" wrap>
          <Text weight="medium">{row.label}</Text>
          <Text size="xs" muted>
            {pick(
              lang,
              `${row.on} accesi, ${row.onRequest} a richiesta, ${row.off} spenti`,
              `${row.on} on, ${row.onRequest} on demand, ${row.off} off`
            )}
          </Text>
        </Row>
      ))}
    </Stack>
  )
}

function Details({ stato, lang }: { stato: Stato; lang: Lang }) {
  const notRead = pick(lang, 'non letta', 'not read')
  const items: { label: string; value: string | number | null; code?: boolean }[] = [
    { label: pick(lang, 'Versione', 'Version'), value: stato.version ?? notRead },
    { label: pick(lang, 'Computer', 'Machine'), value: stato.host ?? pick(lang, 'non letto', 'not read') }
  ]
  if (stato.engine.path) {
    items.push({ label: pick(lang, 'Programma', 'Executable'), value: stato.engine.path, code: true })
  }
  return (
    <Stack gap="xs">
      <KeyValue label={pick(lang, 'Dettagli', 'Details')} items={items} />
      <Row gap="xs" align="center">
        <Text size="xs" muted>
          {pick(lang, 'Ultimo allineamento', 'Last sync')}
        </Text>
        {stato.lastCycle ? (
          <Text size="xs">
            <RelativeTime at={stato.lastCycle.at} />{' '}
            {pick(lang, `con ${stato.lastCycle.warnings} da guardare`, `with ${stato.lastCycle.warnings} warnings`)}
          </Text>
        ) : (
          <Text size="xs" muted>
            {pick(lang, 'non leggibile', 'unavailable')}
          </Text>
        )}
      </Row>
    </Stack>
  )
}
