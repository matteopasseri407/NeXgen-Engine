// "Preparazione di Orca" / "Orca setup": i passi che il motore elenca.
import { atom, Badge, Button, Callout, Code, env, plugin, read, Row, set, Spinner, Stack, Text } from 'orca'
import { langOf, pick } from '../i18n'
import type { Lang } from '../i18n'
import type { OrcaPrep, OrcaStep } from '../types'

const data = atom<OrcaPrep | null>(null)
const loading = atom(false)

export async function loadOrca(): Promise<void> {
  set(loading, true)
  try {
    set(data, await plugin.request('orca.get', { locale: env.locale }, { timeoutMs: 120_000 }))
  } catch (error) {
    set(data, { ok: false, message: error instanceof Error ? error.message : String(error), outdated: false })
  } finally {
    set(loading, false)
  }
}

/** Come lo chiama una persona; un passo che il pannello non conosce porta il suo nome. */
export function nameOf(id: string, lang: Lang = 'it'): string {
  const known: Record<string, [string, string]> = {
    orca: ['Orca installato', 'Orca installed'],
    'server-secrets': ['Chiavi sul server di Orca', 'Secrets on Orca server'],
    panel: ['Pannello NeXgen dentro Orca', 'NeXgen panel inside Orca'],
    'local-models': ['Modelli locali di questa macchina', 'Local models on this machine'],
    team: ['Squadra di base', 'Base team'],
    'machine-bot': ['Bot di questa macchina', 'Machine bot']
  }
  const pair = known[id]
  if (pair) return pick(lang, pair[0], pair[1])
  if (id.startsWith('automation:')) {
    const label = id.split(':').slice(2).join(' ').replace(/-/g, ' ')
    return `${pick(lang, 'Automazione', 'Automation')}: ${label}`
  }
  return id
}

function statusBadge(status: OrcaStep['status'], lang: Lang): { word: string; tone: 'success' | 'warning' | 'neutral' } {
  if (status === 'done') return { word: pick(lang, 'Fatto', 'Done'), tone: 'success' }
  if (status === 'not-applicable') return { word: pick(lang, 'Non serve qui', 'Not needed here'), tone: 'neutral' }
  return { word: pick(lang, 'Da fare', 'To do'), tone: 'warning' }
}

export function PreparazioneOrca() {
  const lang = langOf(env.locale)
  const prep = read(data)
  const checking = read(loading)
  return (
    <Stack gap="xs">
      <Text size="sm" weight="semibold">
        {pick(lang, 'Preparazione di Orca', 'Orca setup')}
      </Text>
      {checking ? <Spinner label={pick(lang, 'Leggo i passi', 'Loading steps')} /> : null}
      {!prep ? (
        <Row>
          <Button size="xs" disabled={checking} onPress={loadOrca}>
            {pick(lang, 'Mostra i passi per Orca', 'Show Orca setup steps')}
          </Button>
        </Row>
      ) : null}
      {prep && !prep.ok ? (
        prep.outdated ? (
          <Text size="xs" muted>
            {pick(
              lang,
              'Questo motore non sa ancora elencare i passi per Orca. Aggiornalo qui sopra, poi premi Rileggi.',
              'This engine cannot list Orca setup steps yet. Update it above, then press Refresh.'
            )}
          </Text>
        ) : (
          <Callout tone="warning" title={pick(lang, 'Non riesco a leggere i passi', 'Cannot read setup steps')}>
            <Text size="xs">{prep.message}</Text>
            <Text size="xs">{pick(lang, 'Premi Rileggi tra poco. Se non cambia, lancia nexgen orca plan in un terminale.', 'Press Refresh shortly, or run nexgen orca plan in a terminal.')}</Text>
          </Callout>
        )
      ) : null}
      {prep && prep.ok ? <Steps steps={prep.steps} lang={lang} /> : null}
    </Stack>
  )
}

function Steps({ steps, lang }: { steps: OrcaStep[]; lang: Lang }) {
  if (steps.length === 0) {
    return (
      <Text size="xs" muted>
        {pick(lang, 'Il motore non ha elencato nessun passo.', 'No steps listed by the engine.')}
      </Text>
    )
  }
  const open = steps.filter((step) => step.status === 'todo').length
  return (
    <Stack gap="sm">
      <Text size="xs" muted>
        {open === 0
          ? pick(lang, 'Non resta niente da fare.', 'Nothing left to do.')
          : open === 1
            ? pick(lang, 'Resta una cosa da fare.', 'One step left.')
            : pick(lang, `Restano ${open} cose da fare.`, `${open} steps left.`)}
      </Text>
      {steps.map((step) => {
        const badge = statusBadge(step.status, lang)
        return (
          <Stack key={step.id} gap="xs">
            <Row justify="between" align="center" gap="xs" wrap>
              <Text weight="medium">{nameOf(step.id, lang)}</Text>
              <Badge tone={badge.tone}>{badge.word}</Badge>
            </Row>
            {step.note ? (
              <Text size="xs" muted>
                {step.note}
              </Text>
            ) : null}
            {step.status === 'todo' && step.who === 'person' && step.command ? (
              <Stack gap="xs">
                <Text size="xs">{pick(lang, 'Tocca a te. Lancia questa riga in un terminale:', 'Your turn. Run this in a terminal:')}</Text>
                <Code>{step.command}</Code>
              </Stack>
            ) : null}
            {step.status === 'todo' && step.who === 'bot' ? (
              <Text size="xs" muted>
                {pick(lang, 'Lo propone un bot dalla scheda di Orca, e lo accetti tu da lì.', 'Proposed by a bot in Orca for you to accept there.')}
              </Text>
            ) : null}
          </Stack>
        )
      })}
    </Stack>
  )
}
