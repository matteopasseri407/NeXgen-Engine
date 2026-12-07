// La sezione "Aggiornamenti" del pannello Stato.
import { atom, Badge, Button, Callout, Code, CodeView, env, plugin, read, Row, set, Spinner, Stack, Text, update } from 'orca'
import type { PanelContext } from 'orca'
import { langOf, pick } from '../i18n'
import type { Lang } from '../i18n'
import type { Aggiornamenti as Data, Checked, ThirdCheck, ThirdItem, ThirdResult, UpdateRun, UpdateStart, UpdateStep } from '../types'

const data = atom<Data | null>(null)
const loading = atom(false)
const running = atom(false)
const steps = atom<UpdateStep[]>([])
const outcome = atom<UpdateRun | null>(null)
const seen = atom<Record<string, ThirdResult>>({})
const approved = atom<Record<string, ThirdResult>>({})
const working = atom<string | null>(null)

const keyOf = (item: ThirdItem): string => `${item.kind}:${item.name}`

export async function loadAggiornamenti(): Promise<void> {
  set(loading, true)
  try {
    set(data, await plugin.request('aggiornamenti.get', { locale: env.locale }, { timeoutMs: 120_000 }))
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    const down: Checked<never> = { ok: false, message, outdated: false }
    set(data, { engine: down, skills: down, mcp: down })
  } finally {
    set(loading, false)
  }
}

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
  const lang = langOf(env.locale)
  set(steps, [])
  set(outcome, null)
  set(running, true)
  let started: UpdateStart
  try {
    started = await plugin.request('aggiornamento.avvia', { locale: env.locale }, { timeoutMs: 30_000 })
  } catch (error) {
    started = {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: pick(lang, 'Chiudi e riapri il pannello, poi guarda la versione qui sopra.', 'Close and reopen the panel, then check the version above.')
    }
  }
  if (!started.ok) {
    set(outcome, { ok: false, sentence: started.sentence, remedy: started.remedy, steps: [] })
    set(running, false)
  }
}

async function look(item: ThirdItem): Promise<void> {
  const lang = langOf(env.locale)
  set(working, keyOf(item))
  let answer: ThirdResult
  try {
    answer = await plugin.request('terzi.vedi', { kind: item.kind, name: item.name, locale: env.locale }, { timeoutMs: 60_000 })
  } catch (error) {
    answer = {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: pick(lang, 'Chiudi e riapri il pannello.', 'Close and reopen the panel.')
    }
  }
  update(seen, (all) => ({ ...all, [keyOf(item)]: answer }))
  set(working, null)
}

async function approve(item: ThirdItem): Promise<void> {
  const lang = langOf(env.locale)
  set(working, keyOf(item))
  let answer: ThirdResult
  try {
    answer = await plugin.request('terzi.approva', { kind: item.kind, name: item.name, locale: env.locale }, { timeoutMs: 120_000 })
  } catch (error) {
    answer = {
      ok: false,
      sentence: error instanceof Error ? error.message : String(error),
      remedy: pick(lang, 'Chiudi e riapri il pannello.', 'Close and reopen the panel.')
    }
  }
  update(approved, (all) => ({ ...all, [keyOf(item)]: answer }))
  set(working, null)
  if (answer.ok) await loadAggiornamenti()
}

export function Aggiornamenti() {
  const lang = langOf(env.locale)
  const current = read(data)
  const checking = read(loading)
  return (
    <Stack gap="sm">
      <Text size="sm" weight="semibold">
        {pick(lang, 'Aggiornamenti', 'Updates')}
      </Text>
      {checking ? <Spinner label={pick(lang, 'Cerco aggiornamenti', 'Checking for updates')} /> : null}
      <Row>
        <Button size="xs" variant={current ? 'ghost' : undefined} disabled={checking} onPress={loadAggiornamenti}>
          {current ? pick(lang, 'Cerca di nuovo', 'Check again') : pick(lang, 'Cerca aggiornamenti', 'Check for updates')}
        </Button>
      </Row>
      {current ? (
        <Stack gap="md">
          <Motore check={current.engine} lang={lang} />
          <Terzi skills={current.skills} mcp={current.mcp} lang={lang} />
        </Stack>
      ) : null}
    </Stack>
  )
}

function Motore({ check, lang }: { check: Data['engine']; lang: Lang }) {
  const isRunning = read(running)
  const done = read(outcome)
  const list = read(steps)
  return (
    <Stack gap="xs">
      {!check.ok ? (
        check.outdated ? (
          <Callout tone="neutral" title={pick(lang, 'Questo motore non sa cercare aggiornamenti', 'This engine cannot check for updates')}>
            <Stack gap="xs">
              <Text size="xs">{pick(lang, 'Aggiornalo a mano: lancia questo comando in un terminale.', 'Update manually: run this command in a terminal.')}</Text>
              <Code>nexgen update</Code>
            </Stack>
          </Callout>
        ) : (
          <Callout tone="warning" title={pick(lang, 'Non riesco a controllare il motore', 'Cannot check the engine')}>
            <Text size="xs">{check.message}</Text>
            <Text size="xs">{pick(lang, 'Premi Rileggi tra poco. Se non cambia, controlla di essere in rete.', 'Press Refresh shortly. Check your network connection if it persists.')}</Text>
          </Callout>
        )
      ) : check.value.available ? (
        <Callout
          tone="accent"
          title={pick(
            lang,
            `C'è una versione nuova del motore${check.value.latest ? `: ${check.value.latest}` : ''}`,
            `New engine version available${check.value.latest ? `: ${check.value.latest}` : ''}`
          )}
        >
          <Stack gap="xs">
            <Text size="xs">
              {check.value.current
                ? pick(lang, `Su questa macchina c'è la ${check.value.current}.`, `Installed on this machine: ${check.value.current}.`)
                : pick(lang, "Non so quale versione c'è qui.", 'Installed version unknown.')}
            </Text>
            {check.value.notes.map((line) => (
              <Text key={line} size="xs" muted>
                {line}
              </Text>
            ))}
            <Row>
              <Button size="xs" tone="accent" disabled={isRunning} onPress={startUpdate}>
                {pick(lang, 'Aggiorna', 'Update')}
              </Button>
            </Row>
          </Stack>
        </Callout>
      ) : (
        <Text size="sm">
          {pick(
            lang,
            `Il motore è all'ultima versione${check.value.current ? `: ${check.value.current}` : ''}.`,
            `Engine is up to date${check.value.current ? `: ${check.value.current}` : ''}.`
          )}
        </Text>
      )}

      {isRunning ? (
        <Spinner label={pick(lang, 'Aggiorno il motore. Non chiudere Orca finché non finisce.', 'Updating engine. Keep Orca open until finished.')} />
      ) : null}
      {list.length > 0 ? (
        <Stack gap="xs">
          {list.map((step, index) => (
            <Text key={`${index}:${step.label}`} size="xs" tone={step.status === 'failed' ? 'danger' : step.status === 'ok' ? 'success' : 'neutral'} muted={step.status === 'running'}>
              {`${
                step.status === 'ok'
                  ? pick(lang, 'Fatto', 'Done')
                  : step.status === 'failed'
                    ? pick(lang, 'Non riuscito', 'Failed')
                    : pick(lang, 'In corso', 'Running')
              }: ${step.label}`}
            </Text>
          ))}
        </Stack>
      ) : null}
      {done ? (
        <Callout
          tone={done.ok ? 'success' : 'danger'}
          title={done.ok ? pick(lang, 'Aggiornamento finito', 'Update finished') : pick(lang, "L'aggiornamento non è finito", 'Update did not finish')}
        >
          <Text size="xs">{done.sentence}</Text>
          {!done.ok ? <Text size="xs">{done.remedy}</Text> : null}
        </Callout>
      ) : null}
    </Stack>
  )
}

function stateWord(state: ThirdItem['state'], lang: Lang): string {
  if (state === 'ready') return pick(lang, 'Pronta', 'Ready')
  if (state === 'waiting') return pick(lang, 'In attesa', 'Waiting')
  return pick(lang, 'Ritirata', 'Retired')
}

function Terzi({ skills, mcp, lang }: { skills: Data['skills']; mcp: Data['mcp']; lang: Lang }) {
  const open = [...(skills.ok ? skills.value.items : []), ...(mcp.ok ? mcp.value.items : [])]
  const upToDate = (skills.ok ? skills.value.unchanged : 0) + (mcp.ok ? mcp.value.unchanged : 0)
  const total = open.length + upToDate
  const down = [
    !skills.ok ? { what: pick(lang, 'le skill', 'skills'), check: skills } : null,
    !mcp.ok ? { what: pick(lang, 'gli strumenti', 'tools'), check: mcp } : null
  ].filter((entry): entry is { what: string; check: Extract<Checked<ThirdCheck>, { ok: false }> } => entry !== null)
  return (
    <Stack gap="xs">
      <Text size="sm" weight="medium">
        {pick(lang, 'Skill e strumenti di terzi', 'Third-party skills and tools')}
      </Text>
      {down.map(({ what, check }) => (
        <Callout key={what} tone="neutral" title={pick(lang, `Non riesco a controllare ${what} di terzi`, `Cannot check third-party ${what}`)}>
          <Text size="xs">
            {check.outdated
              ? pick(lang, 'Questo motore non sa ancora farlo. Aggiornalo qui sopra, poi premi Rileggi.', 'This engine cannot do this yet. Update it above, then press Refresh.')
              : check.message}
          </Text>
        </Callout>
      ))}
      {down.length < 2 && total === 0 ? (
        <Text size="xs" muted>
          {pick(lang, 'Non ci sono skill o strumenti di terzi su questa macchina.', 'No third-party skills or tools on this machine.')}
        </Text>
      ) : null}
      {total > 0 ? (
        <Text size="xs" muted>
          {open.length === 0
            ? pick(lang, `Tutto aggiornato: ${upToDate} ${upToDate === 1 ? 'voce' : 'voci'}.`, `All up to date: ${upToDate}.`)
            : pick(lang, `${upToDate} già aggiornate, ${open.length} da guardare.`, `${upToDate} up to date, ${open.length} to review.`)}
        </Text>
      ) : null}
      {open.map((item) => (
        <ThirdCard key={keyOf(item)} item={item} lang={lang} />
      ))}
    </Stack>
  )
}

function ThirdCard({ item, lang }: { item: ThirdItem; lang: Lang }) {
  const key = keyOf(item)
  const look_ = read(seen)[key]
  const result = read(approved)[key]
  const busy = read(working)
  return (
    <Stack gap="xs">
      <Row justify="between" align="center" gap="xs" wrap>
        <Text weight="semibold">{item.name}</Text>
        <Badge tone={item.state === 'waiting' ? 'warning' : 'neutral'}>{stateWord(item.state, lang)}</Badge>
      </Row>
      {item.reason ? (
        <Text size="xs" muted>
          {item.reason}
        </Text>
      ) : null}
      {item.state === 'retired' ? (
        <Text size="xs" muted>
          {pick(lang, "Il suo autore l'ha ritirata, quindi non riceve più aggiornamenti.", 'Withdrawn by its author, so it no longer receives updates.')}
        </Text>
      ) : null}
      {item.state === 'ready' ? (
        <Text size="xs" muted>
          {pick(
            lang,
            `Si aggiorna da sola al prossimo giro, oppure subito con nexgen ${item.kind === 'skill' ? 'skills' : 'mcp'} update.`,
            `Updates automatically on the next cycle, or now with nexgen ${item.kind === 'skill' ? 'skills' : 'mcp'} update.`
          )}
        </Text>
      ) : null}
      {item.state === 'waiting' ? (
        <Stack gap="xs">
          <Row gap="xs">
            <Button size="xs" variant="outline" disabled={busy !== null} onPress={() => look(item)}>
              {pick(lang, 'Vedi cosa cambia', 'Inspect changes')}
            </Button>
            {look_ && look_.ok && item.approvable ? (
              <Button size="xs" tone="accent" disabled={busy !== null} onPress={() => approve(item)}>
                {pick(lang, 'Approva', 'Approve')}
              </Button>
            ) : null}
          </Row>
          {busy === key ? <Spinner label={pick(lang, 'Aspetto il motore', 'Waiting for engine')} /> : null}
          {look_ && look_.ok ? (
            <CodeView
              code={look_.text.split('\n').slice(0, 60).join('\n') || pick(lang, 'Il motore non ha scritto niente.', 'The engine returned no diff.')}
              label={pick(lang, `Cosa cambia in ${item.name}`, `Changes in ${item.name}`)}
              maxHeight="md"
              wrap
            />
          ) : null}
          {look_ && !look_.ok ? (
            <Callout tone="danger" title={pick(lang, 'Non riesco a mostrare cosa cambia', 'Cannot show changes')}>
              <Text size="xs">{look_.sentence}</Text>
              <Text size="xs">{look_.remedy}</Text>
            </Callout>
          ) : null}
          {result && !result.ok ? (
            <Callout tone="danger" title={pick(lang, 'Non è stata approvata', 'Not approved')}>
              <Text size="xs">{result.sentence}</Text>
              <Text size="xs">{result.remedy}</Text>
            </Callout>
          ) : null}
        </Stack>
      ) : null}
    </Stack>
  )
}
