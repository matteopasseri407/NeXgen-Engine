// "Preparazione di Orca": i passi che il motore elenca, ognuno fatto, da fare o non necessario
// qui. Quando il passo tocca alla persona c'è la riga da copiare. Nessun bottone crea bot: i
// bot nascono solo dalla scheda di Orca, quando la persona accetta.
import { atom, Badge, Callout, Code, plugin, read, Row, set, Spinner, Stack, Text } from 'orca'
import type { OrcaPrep, OrcaStep } from '../types'

const data = atom<OrcaPrep | null>(null)
const loading = atom(false)

export async function loadOrca(): Promise<void> {
  set(loading, true)
  try {
    set(data, await plugin.request('orca.get', undefined, { timeoutMs: 60_000 }))
  } catch (error) {
    set(data, { ok: false, message: error instanceof Error ? error.message : String(error), outdated: false })
  } finally {
    set(loading, false)
  }
}

/** Come lo chiama una persona; un passo che il pannello non conosce porta il suo nome. */
export function nameOf(id: string): string {
  const known: Record<string, string> = {
    orca: 'Orca installato',
    'server-secrets': 'Chiavi sul server di Orca',
    panel: 'Pannello NeXgen dentro Orca',
    'local-models': 'Modelli locali di questa macchina',
    team: 'Squadra di base',
    'machine-bot': 'Bot di questa macchina'
  }
  if (known[id]) return known[id]
  if (id.startsWith('automation:')) return `Automazione: ${id.split(':').slice(2).join(' ').replace(/-/g, ' ')}`
  return id
}

const STATUS: Record<OrcaStep['status'], { word: string; tone: 'success' | 'warning' | 'neutral' }> = {
  done: { word: 'Fatto', tone: 'success' },
  todo: { word: 'Da fare', tone: 'warning' },
  'not-applicable': { word: 'Non serve qui', tone: 'neutral' }
}

export function PreparazioneOrca() {
  const prep = read(data)
  const checking = read(loading)
  return (
    <Stack gap="xs">
      <Text size="sm" weight="semibold">
        Preparazione di Orca
      </Text>
      {checking && !prep ? <Spinner label="Leggo i passi" /> : null}
      {prep && !prep.ok ? (
        prep.outdated ? (
          <Text size="xs" muted>
            Questo motore non sa ancora elencare i passi per Orca. Aggiornalo qui sopra, poi premi Rileggi.
          </Text>
        ) : (
          <Callout tone="warning" title="Non riesco a leggere i passi">
            <Text size="xs">{prep.message}</Text>
            <Text size="xs">Premi Rileggi tra poco. Se non cambia, lancia nexgen orca plan in un terminale.</Text>
          </Callout>
        )
      ) : null}
      {prep && prep.ok ? <Steps steps={prep.steps} /> : null}
    </Stack>
  )
}

function Steps({ steps }: { steps: OrcaStep[] }) {
  if (steps.length === 0) {
    return (
      <Text size="xs" muted>
        Il motore non ha elencato nessun passo.
      </Text>
    )
  }
  const open = steps.filter((step) => step.status === 'todo').length
  return (
    <Stack gap="sm">
      <Text size="xs" muted>
        {open === 0 ? 'Non resta niente da fare.' : open === 1 ? 'Resta una cosa da fare.' : `Restano ${open} cose da fare.`}
      </Text>
      {steps.map((step) => (
        <Stack key={step.id} gap="xs">
          <Row justify="between" align="center" gap="xs" wrap>
            <Text weight="medium">{nameOf(step.id)}</Text>
            <Badge tone={STATUS[step.status].tone}>{STATUS[step.status].word}</Badge>
          </Row>
          {step.note ? (
            <Text size="xs" muted>
              {step.note}
            </Text>
          ) : null}
          {step.status === 'todo' && step.who === 'person' && step.command ? (
            <Stack gap="xs">
              <Text size="xs">Tocca a te. Lancia questa riga in un terminale:</Text>
              <Code>{step.command}</Code>
            </Stack>
          ) : null}
          {step.status === 'todo' && step.who === 'bot' ? (
            <Text size="xs" muted>
              Lo propone un bot dalla scheda di Orca, e lo accetti tu da lì.
            </Text>
          ) : null}
        </Stack>
      ))}
    </Stack>
  )
}
