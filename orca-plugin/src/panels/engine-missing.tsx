// Quello che il pannello dice quando il comando nexgen non c'è: lo usano tutti e due i pannelli.
import { Callout, env, Stack, Text } from 'orca'
import { langOf, pick } from '../i18n'
import type { Engine } from '../types'

export function EngineMissing({ engine }: { engine: Engine }) {
  const lang = langOf(env.locale)
  const tried = engine.tried.slice(0, 2).join(pick(lang, ' oppure ', ' or '))
  return (
    <Callout tone="warning" title={pick(lang, 'Il motore non risponde', 'The engine is not responding')}>
      <Stack gap="xs">
        <Text size="sm">
          {pick(
            lang,
            "Non trovo il comando nexgen, quindi non c'è niente da leggere.",
            'Cannot find the nexgen command, so there is nothing to read.'
          )}
        </Text>
        {engine.refused ? <Text size="xs">{engine.refused}</Text> : null}
        {tried ? (
          <Text size="xs" muted>
            {pick(lang, 'Ho guardato qui:', 'Checked:')} {tried}
          </Text>
        ) : null}
        <Text size="xs">
          {pick(
            lang,
            'Se il motore è installato, scrivi il percorso del comando in Impostazioni, NeXgen, Percorso di nexgen. Se non lo è, installalo con install.ps1 e riapri questo pannello.',
            'If the engine is installed, set the path in Settings, NeXgen, nexgen path. Otherwise install it and reopen this panel.'
          )}
        </Text>
      </Stack>
    </Callout>
  )
}

/** Il motore c'è ma il pannello è più nuovo: una riga, con il rimedio. */
export function EngineOutdated() {
  const lang = langOf(env.locale)
  return (
    <Callout tone="warning" title={pick(lang, 'Il motore è più vecchio del pannello', 'The engine is older than this panel')}>
      <Text size="xs">{pick(lang, 'Aggiorna NeXgen Engine: nexgen update', 'Update NeXgen Engine: nexgen update')}</Text>
    </Callout>
  )
}
