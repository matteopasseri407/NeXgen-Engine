// "NeXgen: strumenti" / "NeXgen: tools".
import { atom, Badge, Box, Button, Callout, EmptyState, env, Heading, plugin, read, Row, set, Spinner, Stack, Text } from 'orca'
import { langOf, needsFour, pick } from '../i18n'
import type { Lang } from '../i18n'
import type { CliInfo, RemoveResult, SkillRow, Strumenti, ToolRow } from '../types'
import { EngineMissing, EngineOutdated } from './engine-missing'
import { behindGateway, canGoBehind, DirectSwitch, GatewayHeader, openRows, refreshInside, ServerFacts } from './gateway'
import { clearActionNotice, Interruttori, showActionNotice, ToggleNotice } from './interruttori'
import { AddMcpSection, MissingKeysBanner } from './mcp-manage'
import { AddSkillSection, RemoveSkill } from './skill-manage'

const data = atom<Strumenti | null>(null)
const failure = atom<string | null>(null)
const busy = atom(false)
const pendingRemove = atom<{ name: string; sentence: string } | null>(null)
const removing = atom<string | null>(null)

// Quello che la persona ha già chiesto resta chiesto: dopo una modifica si rilegge allo stesso modo.
const details = atom(false)

async function load(fresh = false): Promise<void> {
  set(busy, true)
  try {
    const answer = await plugin.request('strumenti.get', { locale: env.locale, fresh, details: read(details) }, { timeoutMs: 120_000 })
    set(data, answer)
    set(failure, null)
    await refreshInside(fresh)
  } catch (error) {
    set(failure, error instanceof Error ? error.message : String(error))
  } finally {
    set(busy, false)
  }
}

async function checkKeys(): Promise<void> {
  set(details, true)
  await load()
}

export function setup(): void {
  void load()
}

async function askRemove(name: string): Promise<void> {
  const lang = langOf(env.locale)
  clearActionNotice()
  set(pendingRemove, null)
  set(removing, name)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.remove.dry', { name, locale: env.locale }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: pick(lang, 'Chiudi e riapri il pannello.', 'Close and reopen the panel.')
    }
  }
  set(removing, null)
  if (answer.ok) set(pendingRemove, { name, sentence: answer.sentence })
  else showActionNotice(answer)
}

async function confirmRemove(name: string): Promise<void> {
  const lang = langOf(env.locale)
  set(pendingRemove, null)
  set(removing, name)
  let answer: RemoveResult
  try {
    answer = await plugin.request('mcp.remove.apply', { name, locale: env.locale }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: pick(lang, 'Chiudi e riapri il pannello.', 'Close and reopen the panel.')
    }
  }
  set(removing, null)
  showActionNotice(answer)
  if (answer.ok) await load()
}

function noteBadge(note: string | null, lang: Lang): { tone: 'warning' | 'accent'; text: string } | null {
  if (!note) return null
  if (note.startsWith('serve ')) {
    const key = note.slice(6)
    return { tone: 'warning', text: pick(lang, `aspetta ${key}`, `needs ${key}`) }
  }
  if (note.startsWith('in prova')) return { tone: 'accent', text: pick(lang, 'in prova', 'trial') }
  return null
}

function switchNote(note: string | null, lang: Lang): string | null {
  if (!note) return null
  if (note.includes('4.0')) return needsFour(lang)
  return note
}

function originText(origin: string, lang: Lang): string {
  if (origin === 'motore') return pick(lang, 'motore', 'engine')
  if (origin === 'esterna') return pick(lang, 'esterna', 'third-party')
  return origin
}

function stateText(state: string, lang: Lang): string {
  if (state === 'non in libreria') return pick(lang, 'non in libreria', 'not in library')
  if (state === 'non dichiarata') return pick(lang, 'non dichiarata', 'undeclared')
  return state
}

function removeReasonText(row: ToolRow, lang: Lang): string | null {
  if (!row.removeReason) return null
  if (lang === 'en' && row.removeReason.startsWith('Server del motore')) return 'Engine server: cannot be removed here.'
  if (lang === 'en' && row.removeReason.startsWith('Server in prova')) return 'Trial server: run nexgen mcp drop in a terminal.'
  return row.removeReason
}

export default function StrumentiPanel() {
  const lang = langOf(env.locale)
  const strumenti = read(data)
  const problem = read(failure)
  const loading = read(busy)
  const outside = strumenti?.skills.filter((skill) => skill.origin === 'fuori elenco') ?? []
  const skills = strumenti?.skills.filter((skill) => skill.origin !== 'fuori elenco') ?? []
  const disabledNote = switchNote(strumenti?.switches.note ?? null, lang)

  return (
    <Stack gap="md">
      <Row justify="between" align="center">
        <Heading>{pick(lang, 'Strumenti e skill', 'Tools and skills')}</Heading>
        <Button
          size="xs"
          variant="ghost"
          icon="refresh"
          tooltip={pick(lang, "Rileggi l'elenco dal motore", 'Reload list from engine')}
          disabled={loading}
          onPress={() => load(true)}
        >
          {pick(lang, 'Rileggi', 'Refresh')}
        </Button>
      </Row>

      {loading && !strumenti ? <Spinner label={pick(lang, 'Leggo il motore', 'Reading engine')} /> : null}

      {problem ? (
        <Callout tone="danger" title={pick(lang, 'Il pannello non ha risposto', 'Panel did not respond')}>
          <Text size="xs">{problem}</Text>
          <Text size="xs">{pick(lang, 'Premi Rileggi. Se non cambia, chiudi e riapri il pannello.', 'Press Refresh. If it stays, close and reopen the panel.')}</Text>
        </Callout>
      ) : null}

      {strumenti && !strumenti.engine.found ? <EngineMissing engine={strumenti.engine} /> : null}

      {strumenti && strumenti.engine.found && strumenti.outdated ? <EngineOutdated /> : null}

      {strumenti && !strumenti.outdated && strumenti.loaded === false && strumenti.error ? (
        <Callout tone="warning" title={pick(lang, 'Il motore non ha risposto', 'The engine did not answer')}>
          <Text size="xs">{strumenti.error}</Text>
          <Text size="xs">{pick(lang, 'Premi Rileggi. Se non cambia, lancia nexgen doctor in un terminale.', 'Press Refresh. If it stays, run nexgen doctor in a terminal.')}</Text>
        </Callout>
      ) : null}

      {strumenti && strumenti.engine.found && !strumenti.outdated && strumenti.loaded !== false ? (
        <Stack gap="md">
          <Text size="sm" muted>
            {pick(
              lang,
              'Per ogni strumento e ogni skill scegli quali CLI la usano. Un clic ti dice cosa cambia e aspetta il tuo sì.',
              'Choose which CLIs use each tool and skill. A click previews what changes and waits for your confirmation.'
            )}
          </Text>

          <ToggleNotice />

          {strumenti.error ? (
            <Callout tone="warning" title={pick(lang, 'Il motore ha risposto a metà', 'Partial engine response')}>
              <Text size="xs">{strumenti.error}</Text>
            </Callout>
          ) : null}

          {!strumenti.switches.available && disabledNote ? (
            <Callout tone="neutral" title={pick(lang, 'Gli interruttori sono spenti', 'Switches are disabled')}>
              <Text size="xs">{disabledNote}</Text>
              <Text size="xs" muted>
                {pick(
                  lang,
                  "L'elenco si legge lo stesso. Aggiorna NeXgen Engine: nexgen update",
                  'The list can still be read. Update NeXgen Engine: nexgen update'
                )}
              </Text>
            </Callout>
          ) : null}

          <Stack gap="sm">
            <Text size="sm" weight="semibold">
              {pick(lang, 'Strumenti', 'Tools')}
            </Text>
            <MissingKeysBanner missingKeys={strumenti.missingKeys} />
            {!strumenti.checked ? (
              <Stack gap="xs">
                {loading ? <Spinner label={pick(lang, 'Sto leggendo', 'Reading')} /> : null}
                <Row>
                  <Button size="xs" variant="ghost" disabled={loading} onPress={checkKeys}>
                    {pick(lang, 'Controlla chiavi mancanti', 'Check missing keys')}
                  </Button>
                </Row>
              </Stack>
            ) : null}
            <AddMcpSection clis={strumenti.clis} available={strumenti.switches.available} reload={() => load()} />
            {strumenti.rows.length === 0 ? (
              <EmptyState
                title={pick(lang, 'Nessuno strumento', 'No tools')}
                description={pick(
                  lang,
                  'Il motore non ne ha elencati. Apri un terminale e lancia nexgen mcp plan per vedere perché.',
                  'None listed by the engine. Run nexgen mcp plan in a terminal to see why.'
                )}
                icon="plug"
              />
            ) : (
              <ToolList strumenti={strumenti} lang={lang} />
            )}
            {strumenti.trials.length > 0 ? (
              <Text size="xs" muted>
                {pick(lang, `In prova su questa macchina: ${strumenti.trials.join(', ')}.`, `On trial on this machine: ${strumenti.trials.join(', ')}.`)}
              </Text>
            ) : null}
          </Stack>

          {strumenti.problems.length > 0 ? (
            <Callout tone="warning" title={pick(lang, 'Il motore segnala', 'Engine warnings')}>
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
              {pick(lang, 'Skill', 'Skills')}
            </Text>
            <AddSkillSection clis={strumenti.clis} available={strumenti.switches.available} reload={() => load()} />
            {skills.length === 0 ? (
              <EmptyState
                title={pick(lang, 'Nessuna skill', 'No skills')}
                description={pick(
                  lang,
                  'Aggiungi una skill per iniziare.',
                  'Add a skill to get started.'
                )}
                icon="puzzle"
              />
            ) : (
              skills.map((skill) => (
                <SkillCard key={skill.name} skill={skill} clis={strumenti.clis} available={strumenti.switches.available} lang={lang} />
              ))
            )}
            {outside.length > 0 ? (
              <Text size="xs" muted>
                {pick(
                  lang,
                  `Queste skill non sono nell'elenco del motore, quindi le CLI non le ricevono: ${outside.map((skill) => skill.name).join(', ')}.`,
                  `These skills are outside the engine manifest, so CLIs do not receive them: ${outside.map((skill) => skill.name).join(', ')}.`
                )}
              </Text>
            ) : null}
          </Stack>
        </Stack>
      ) : null}
    </Stack>
  )
}

/** Un elenco solo; con lazy-mcp presente, i server dietro il gateway stanno nel suo gruppo. */
function ToolList({ strumenti, lang }: { strumenti: Strumenti; lang: Lang }) {
  const { rows, clis } = strumenti
  const available = strumenti.switches.available
  const grouped = rows.some((row) => row.name === 'lazy-mcp')
  const hidden = grouped ? rows.filter(behindGateway) : []
  const reload = () => load()
  const card = (row: ToolRow, extra?: unknown) => (
    <ToolCard key={row.name} row={row} clis={clis} available={available} lang={lang} extra={extra} />
  )
  return (
    <Stack gap="sm">
      {rows
        .filter((row) => !hidden.includes(row))
        .map((row) => {
          if (!grouped) return card(row)
          if (row.name !== 'lazy-mcp') {
            return card(row, canGoBehind(row) ? <DirectSwitch name={row.name} direct available={available} reload={reload} /> : null)
          }
          return (
            <Stack key={row.name} gap="sm">
              {card(row, <GatewayHeader size={hidden.length} />)}
              {openRows(hidden).map((inner) =>
                card(
                  inner,
                  <Stack gap="xs">
                    <ServerFacts name={inner.name} />
                    <DirectSwitch name={inner.name} direct={false} available={available} reload={reload} />
                  </Stack>
                )
              )}
            </Stack>
          )
        })}
    </Stack>
  )
}

function ToolCard({
  row,
  clis,
  available,
  lang,
  extra
}: {
  row: ToolRow
  clis: readonly CliInfo[]
  available: boolean
  lang: Lang
  extra?: unknown
}) {
  const waiting = read(pendingRemove)
  const busyName = read(removing)
  const mine = waiting?.name === row.name ? waiting : null
  const reason = removeReasonText(row, lang)
  const disabled = !available || !row.removable || busyName !== null || waiting !== null
  const badge = noteBadge(row.note, lang)
  return (
    <Box background="card" border radius="md" padding="sm">
      <Stack gap="xs">
        <Row justify="between" align="center" gap="xs" wrap>
          <Row gap="xs" align="center" wrap>
            <Text weight="semibold">{row.name}</Text>
            {badge ? <Badge tone={badge.tone}>{badge.text}</Badge> : null}
          </Row>
          <Button
            key={`remove:${row.name}`}
            size="xs"
            variant="ghost"
            tone="danger"
            icon="delete"
            tooltip={reason ?? pick(lang, `Togli ${row.name}`, `Remove ${row.name}`)}
            disabled={disabled}
            onPress={() => {
              void askRemove(row.name)
            }}
          >
            {pick(lang, 'Togli', 'Remove')}
          </Button>
        </Row>
        {!row.removable && reason ? (
          <Text size="xs" muted>
            {reason}
          </Text>
        ) : null}
        {busyName === row.name ? (
          <Text size="xs" muted>
            {pick(lang, 'Chiedo al motore…', 'Asking the engine…')}
          </Text>
        ) : null}
        {mine ? (
          <Box background="muted" radius="md" padding="sm" border="danger">
            <Stack gap="xs">
              <Text size="sm">{mine.sentence}</Text>
              <Row gap="xs">
                <Button size="xs" tone="danger" onPress={() => confirmRemove(row.name)}>
                  {pick(lang, 'Sì, togli', 'Yes, remove')}
                </Button>
                <Button size="xs" variant="ghost" onPress={() => set(pendingRemove, null)}>
                  {pick(lang, 'Annulla', 'Cancel')}
                </Button>
              </Row>
            </Stack>
          </Box>
        ) : null}
        {extra}
        <Interruttori kind="mcp" name={row.name} clis={clis} cells={row.cells} available={available} reload={() => load()} />
      </Stack>
    </Box>
  )
}

function SkillCard({ skill, clis, available, lang }: { skill: SkillRow; clis: readonly CliInfo[]; available: boolean; lang: Lang }) {
  const modeDesc =
    skill.mode === 'sempre'
      ? pick(lang, 'Sempre a disposizione.', 'Always available.')
      : pick(lang, 'La CLI la usa quando serve.', 'Loaded by the CLI on demand.')
  return (
    <Box background="card" border radius="md" padding="sm">
      <Stack gap="xs">
        <Row justify="between" align="center" gap="xs" wrap>
          <Text weight="semibold">{skill.name}</Text>
          {skill.state !== 'pronta' ? <Badge tone="warning">{stateText(skill.state, lang)}</Badge> : null}
          <RemoveSkill name={skill.name} engineOwned={skill.engineOwned === true || skill.origin === 'motore'} available={available} reload={() => load()} />
        </Row>
        <Text size="xs" muted>
          {`${pick(lang, 'Viene da:', 'Origin:')} ${originText(skill.origin, lang)}. ${modeDesc}`}
        </Text>
        {skill.cells ? (
          <Interruttori kind="skill" name={skill.name} clis={clis} cells={skill.cells} available={available} reload={() => load()} />
        ) : (
          <Text size="xs" muted>
            {pick(lang, 'Questo motore non dice per quali CLI è accesa. Aggiorna NeXgen Engine: nexgen update', 'This engine version does not report per-CLI targets. Update NeXgen Engine: nexgen update')}
          </Text>
        )}
      </Stack>
    </Box>
  )
}
