// "NeXgen: stato". Sola lettura: il worker chiede al motore, il pannello racconta.
import {
  atom,
  Badge,
  Button,
  Callout,
  Heading,
  KeyValue,
  plugin,
  read,
  RelativeTime,
  Row,
  set,
  Spinner,
  Stack,
  Text
} from 'orca'
import type { PanelContext } from 'orca'
import type { Stato } from '../types'
import { Aggiornamenti, listenAggiornamenti, loadAggiornamenti } from './aggiornamenti'
import { EngineMissing } from './engine-missing'
import { loadOrca, PreparazioneOrca } from './orca-prep'

/** L'ultima risposta del worker; null finché non arriva. */
const data = atom<Stato | null>(null)
/** Il messaggio quando la richiesta stessa non torna. */
const failure = atom<string | null>(null)
const busy = atom(false)

async function loadStato(): Promise<void> {
  set(busy, true)
  try {
    const answer = await plugin.request('stato.get', undefined, { timeoutMs: 60_000 })
    set(data, answer)
    set(failure, null)
  } catch (error) {
    set(failure, error instanceof Error ? error.message : String(error))
  } finally {
    set(busy, false)
  }
}

/** Il pulsante rilegge tutto: lo stato subito, gli aggiornamenti dopo, perché sono più lenti. */
async function load(): Promise<void> {
  await Promise.all([loadStato(), loadAggiornamenti(), loadOrca()])
}

/** Gira una volta prima del primo disegno. */
export function setup(ctx: PanelContext): void {
  listenAggiornamenti(ctx)
  void load()
}

export default function StatoPanel() {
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
            tooltip="Rileggi lo stato dal motore"
            disabled={loading}
            onPress={load}
          >
            Rileggi
          </Button>
        </Row>
      </Row>

      {loading && !stato ? <Spinner label="Leggo il motore" /> : null}

      {problem ? (
        <Callout tone="danger" title="Il pannello non ha risposto">
          <Text size="xs">{problem}</Text>
        </Callout>
      ) : null}

      {stato && !stato.engine.found ? <EngineMissing engine={stato.engine} /> : null}

      {stato && stato.engine.found ? (
        <Stack gap="md">
          {stato.alignment ? <Alignment stato={stato} /> : null}
          <Aggiornamenti />
          {stato.doctor ? <Doctor stato={stato} /> : null}
          {stato.error ? (
            <Callout tone="warning" title="Il motore ha risposto a metà">
              <Text size="xs">{stato.error}</Text>
            </Callout>
          ) : null}
          <Connettori stato={stato} />
          <PreparazioneOrca />
          <Details stato={stato} />
        </Stack>
      ) : null}
    </Stack>
  )
}

function Alignment({ stato }: { stato: Stato }) {
  const alignment = stato.alignment
  if (!alignment) return null
  if (alignment.aligned) {
    return <Callout tone="success" title="Tutto è allineato" />
  }
  const count = alignment.pending.length
  return (
    <Callout tone="warning" title="Qualcosa non è allineato">
      <Stack gap="xs">
        <Text size="xs">
          {count === 1
            ? 'Il motore sistemerà una cosa al prossimo allineamento.'
            : `Il motore sistemerà ${count} cose al prossimo allineamento.`}
        </Text>
        {count === 0 ? (
          <Text size="xs" muted>
            Il motore vede una differenza ma non dice quale.
          </Text>
        ) : null}
        {alignment.attention > 0 ? (
          <Text size="xs" muted>
            {alignment.attention === 1
              ? 'Una cosa da guardare.'
              : `${alignment.attention} cose da guardare.`}
          </Text>
        ) : null}
        <Text size="xs" muted>
          Per vederle adesso, lancia nexgen plan in un terminale.
        </Text>
      </Stack>
    </Callout>
  )
}

function Doctor({ stato }: { stato: Stato }) {
  const doctor = stato.doctor
  if (!doctor) return null
  return (
    <Stack gap="xs">
      <Row gap="xs" align="center" wrap>
        <Text size="sm" weight="semibold">
          Controllo della macchina
        </Text>
        <Badge tone={doctor.healthy ? 'success' : 'warning'}>
          {`${doctor.ok} a posto, ${doctor.warnings} da guardare`}
        </Badge>
        {doctor.broken > 0 ? <Badge tone="danger">{`${doctor.broken} rotti`}</Badge> : null}
      </Row>
      {doctor.first?.message ? (
        <Text size="xs" muted>
          {doctor.first.message}
        </Text>
      ) : null}
      {doctor.first?.action ? (
        <Text size="xs">Per sistemare: {doctor.first.action}</Text>
      ) : null}
    </Stack>
  )
}

function Connettori({ stato }: { stato: Stato }) {
  return (
    <Stack gap="xs">
      <Text size="sm" weight="semibold">
        Strumenti per ogni CLI
      </Text>
      {stato.perCli.map((row) => (
        <Row key={row.cli} justify="between" align="center" gap="xs" wrap>
          <Text weight="medium">{row.label}</Text>
          <Text size="xs" muted>
            {`${row.on} accesi, ${row.onRequest} a richiesta, ${row.off} spenti`}
          </Text>
        </Row>
      ))}
    </Stack>
  )
}

function Details({ stato }: { stato: Stato }) {
  const items: { label: string; value: string | number | null; code?: boolean }[] = [
    { label: 'Versione', value: stato.version ?? 'non letta' },
    { label: 'Computer', value: stato.host ?? 'non letto' }
  ]
  if (stato.engine.path) {
    items.push({ label: 'Programma', value: stato.engine.path, code: true })
  }
  return (
    <Stack gap="xs">
      <KeyValue label="Dettagli" items={items} />
      <Row gap="xs" align="center">
        <Text size="xs" muted>
          Ultimo allineamento
        </Text>
        {stato.lastCycle ? (
          <Text size="xs">
            <RelativeTime at={stato.lastCycle.at} /> {`con ${stato.lastCycle.warnings} da guardare`}
          </Text>
        ) : (
          <Text size="xs" muted>
            non leggibile
          </Text>
        )}
      </Row>
    </Stack>
  )
}
