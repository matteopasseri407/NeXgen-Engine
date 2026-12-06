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
  Table,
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
    return <Callout tone="success" title="La macchina è allineata" />
  }
  const count = alignment.pending.length
  return (
    <Callout tone="warning" title="C'è qualcosa da rifare">
      <Stack gap="xs">
        <Text size="xs">
          {count === 1
            ? 'Il motore rifarebbe una cosa al prossimo giro di allineamento.'
            : `Il motore rifarebbe ${count} cose al prossimo giro di allineamento.`}
        </Text>
        {count === 0 ? (
          <Text size="xs" muted>
            Il motore vede una differenza ma non ne scrive il motivo.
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
        <Text size="sm" weight="medium">
          Doctor
        </Text>
        <Badge tone={doctor.healthy ? 'success' : 'warning'}>
          {`${doctor.ok} passati, ${doctor.warnings} avvisi`}
        </Badge>
        {doctor.broken > 0 ? <Badge tone="danger">{`${doctor.broken} guasti`}</Badge> : null}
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
      <Text size="sm" weight="medium">
        Connettori per CLI
      </Text>
      <Table
        label="Connettori visti da ogni CLI"
        columns={[
          { key: 'cli', label: 'CLI', width: 'auto', minWidth: 'xs' },
          { key: 'on', label: 'Accesi', width: 'xs', align: 'end' },
          { key: 'request', label: 'A richiesta', width: 'xs', align: 'end' },
          { key: 'off', label: 'Non previsti', width: 'xs', align: 'end' }
        ]}
        rows={stato.perCli.map((row) => ({
          key: row.cli,
          cells: { cli: row.label, on: row.on, request: row.onRequest, off: row.off }
        }))}
        maxHeight="md"
      />
    </Stack>
  )
}

function Details({ stato }: { stato: Stato }) {
  const items: { label: string; value: string | number | null; code?: boolean }[] = [
    { label: 'Motore', value: stato.version ?? 'non letto' },
    { label: 'Macchina', value: stato.host ?? 'non letta' }
  ]
  if (stato.engine.path) {
    items.push({ label: 'Comando', value: stato.engine.path, code: true })
  }
  return (
    <Stack gap="xs">
      <KeyValue label="Dettagli" items={items} />
      <Row gap="xs" align="center">
        <Text size="xs" muted>
          Ultimo giro
        </Text>
        {stato.lastCycle ? (
          <Text size="xs">
            <RelativeTime at={stato.lastCycle.at} /> {`con ${stato.lastCycle.warnings} avvisi`}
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
