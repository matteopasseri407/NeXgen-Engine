// Quello che il pannello dice quando il comando nexgen non c'è: lo usano tutti e due i pannelli.
import { Callout, Stack, Text } from 'orca'
import type { Engine } from '../types'

export function EngineMissing({ engine }: { engine: Engine }) {
  const tried = engine.tried.slice(0, 2).join(' oppure ')
  return (
    <Callout tone="warning" title="Il motore non risponde">
      <Stack gap="xs">
        <Text size="sm">Non trovo il comando nexgen, quindi non c'è niente da leggere.</Text>
        {engine.refused ? <Text size="xs">{engine.refused}</Text> : null}
        {tried ? (
          <Text size="xs" muted>
            Ho guardato qui: {tried}
          </Text>
        ) : null}
        <Text size="xs">
          Se il motore è installato, scrivi il percorso del comando in Impostazioni, NeXgen, Percorso di
          nexgen. Se non lo è, installalo con install.ps1 e riapri questo pannello.
        </Text>
      </Stack>
    </Callout>
  )
}
