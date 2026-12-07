// Modulo e conferme per aggiungere e togliere skill senza inserire contenuti.
import { atom, Box, Button, Checkbox, Code, env, Input, plugin, read, Row, set, Stack, Text } from 'orca'
import { langOf, pick } from '../i18n'
import type { CliInfo, SkillAddInput, SkillResult } from '../types'
import { showActionNotice } from './interruttori'

const opened = atom(false)
const name = atom('')
const source = atom('vault')
const path = atom('')
const selected = atom<Record<string, boolean>>({})
const pending = atom<{ input: SkillAddInput; result: SkillResult } | null>(null)
const approval = atom(false)
const busy = atom(false)
const removing = atom<{ name: string; result: SkillResult } | null>(null)

async function add(input: SkillAddInput, dry: boolean, reload: () => Promise<void>): Promise<void> {
  set(busy, true)
  let result: SkillResult
  try {
    result = dry
      ? await plugin.request('skill.add.dry', { ...input, locale: env.locale }, { timeoutMs: 120_000 })
      : await plugin.request('skill.add.apply', { ...input, locale: env.locale }, { timeoutMs: 120_000 })
  } catch (error) {
    result = { ok: false, sentence: String(error), remedy: pick(langOf(env.locale), 'Riprova dal pannello.', 'Try again from the panel.') }
  }
  set(busy, false)
  set(approval, false)
  if (!result.ok) { set(pending, null); showActionNotice(result); return }
  if (dry || result.waiting) { set(pending, { input: { ...input, approve: false }, result }); return }
  set(pending, null)
  set(opened, false)
  set(name, '')
  set(source, 'vault')
  set(path, '')
  set(selected, {})
  showActionNotice(result)
  await reload()
}

export function AddSkillSection({ clis, available, reload }: { clis: readonly CliInfo[]; available: boolean; reload: () => Promise<void> }) {
  const lang = langOf(env.locale)
  const preview = read(pending)
  const working = read(busy)
  if (!read(opened)) return <Row><Button key="add-skill:open" size="xs" disabled={!available} onPress={() => set(opened, true)}>{pick(lang, 'Aggiungi skill', 'Add skill')}</Button></Row>
  const invalidate = () => { set(pending, null); set(approval, false) }
  return <Box background="card" border radius="md" padding="sm"><Stack gap="xs">
    <Text weight="semibold">{pick(lang, 'Nuova skill', 'New skill')}</Text>
    <Input key="add-skill:name" label={pick(lang, 'Nome', 'Name')} value={read(name)} disabled={working} onChange={(v) => { set(name, v); invalidate() }} />
    <Input key="add-skill:source" label={pick(lang, 'Origine: vault o owner/repo', 'Source: vault or owner/repo')} value={read(source)} disabled={working} onChange={(v) => { set(source, v); invalidate() }} />
    <Input key="add-skill:path" label={pick(lang, 'Cartella nel repository (opzionale)', 'Repository folder (optional)')} value={read(path)} disabled={working} onChange={(v) => { set(path, v); invalidate() }} />
    <Text size="xs">{pick(lang, 'CLI destinatarie', 'Target CLIs')}</Text>
    <Row wrap gap="sm">{clis.map((cli) => <Checkbox key={`add-skill:cli:${cli.key}`} label={cli.label} checked={read(selected)[cli.key] ?? true} disabled={working} onChange={(v) => { set(selected, { ...read(selected), [cli.key]: v }); invalidate() }} />)}</Row>
    {preview ? <Stack gap="xs">
      <Text>{preview.result.sentence}</Text>
      {preview.result.entry ? <Code>{preview.result.entry}</Code> : null}
      {preview.result.verdict ? <Text>{pick(lang, 'Giudizio:', 'Verdict:')} {preview.result.verdict}</Text> : null}
      {preview.result.reasons?.map((reason) => <Text key={reason}>{reason}</Text>)}
      {preview.result.plain ? <Text>{preview.result.plain}</Text> : null}
      {preview.result.waiting ? read(approval) ? <Stack gap="xs">
        <Text>{pick(lang, 'Confermi approvazione e aggiunta?', 'Confirm approval and addition?')}</Text>
        <Button key="add-skill:confirm-approve" disabled={working} onPress={() => add({ ...preview.input, approve: true }, false, reload)}>{pick(lang, 'Conferma approvazione', 'Confirm approval')}</Button>
        <Button onPress={() => set(approval, false)}>{pick(lang, 'Annulla', 'Cancel')}</Button>
      </Stack> : <Button key="add-skill:approve" disabled={working} onPress={() => set(approval, true)}>{pick(lang, 'Approva e aggiungi', 'Approve and add')}</Button>
        : <Button key="add-skill:confirm" disabled={working} onPress={() => add(preview.input, false, reload)}>{pick(lang, 'Conferma e aggiungi', 'Confirm and add')}</Button>}
    </Stack> : <Button key="add-skill:preview" disabled={working} onPress={() => add({ name: read(name).trim(), source: read(source).trim(), ...(read(path).trim() ? { path: read(path).trim() } : {}), targets: clis.filter((cli) => read(selected)[cli.key] ?? true).map((cli) => cli.key) }, true, reload)}>{pick(lang, 'Anteprima', 'Preview')}</Button>}
    <Button disabled={working} onPress={() => { set(opened, false); invalidate() }}>{pick(lang, 'Chiudi', 'Close')}</Button>
  </Stack></Box>
}

async function remove(name: string, dry: boolean, reload: () => Promise<void>): Promise<void> {
  set(busy, true)
  let result: SkillResult
  try {
    result = dry ? await plugin.request('skill.remove.dry', { name, locale: env.locale }, { timeoutMs: 60_000 }) : await plugin.request('skill.remove.apply', { name, locale: env.locale }, { timeoutMs: 60_000 })
  } catch (error) { result = { ok: false, sentence: String(error), remedy: pick(langOf(env.locale), 'Riprova dal pannello.', 'Try again from the panel.') } }
  set(busy, false)
  if (result.ok && dry) set(removing, { name, result })
  else { set(removing, null); showActionNotice(result); if (result.ok) await reload() }
}

export function RemoveSkill({ name, engineOwned, available, reload }: { name: string; engineOwned: boolean; available: boolean; reload: () => Promise<void> }) {
  const lang = langOf(env.locale)
  const current = read(removing)
  return <Stack gap="xs">
    <Button key={`remove-skill:${name}`} size="xs" tone="danger" disabled={!available || engineOwned || read(busy) || current !== null} onPress={() => remove(name, true, reload)}>{pick(lang, 'Togli', 'Remove')}</Button>
    {engineOwned ? <Text size="xs" muted>{pick(lang, 'Skill del motore: usa gli interruttori per disattivarla.', 'Engine skill: use the switches to turn it off.')}</Text> : null}
    {current?.name === name ? <Stack gap="xs"><Text>{current.result.sentence}</Text><Button key="remove-skill:confirm" tone="danger" disabled={read(busy)} onPress={() => remove(name, false, reload)}>{pick(lang, 'Sì, togli', 'Yes, remove')}</Button><Button onPress={() => set(removing, null)}>{pick(lang, 'Annulla', 'Cancel')}</Button></Stack> : null}
  </Stack>
}
