// L'unico punto che avvia un processo. La regola: mai una finestra, nemmeno per un attimo.
// Su Windows il `nexgen.cmd` installato si salta: parte direttamente il Python del motore che il
// .cmd avrebbe chiamato, con la console nascosta (`windowsHide`), che ogni suo figlio eredita.
import { spawn } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'

type Env = Record<string, string | undefined>

export type Launch = {
  file: string
  args: string[]
  options: { windowsHide: true; windowsVerbatimArguments: boolean; env: Env }
}

/** Le due righe del launcher che dicono quale script e quale ambiente Python usare. */
type Launcher = { entry: string; runtime: string }

const known = new Map<string, Launcher>()

function readLauncher(path: string): Launcher | null {
  const cached = known.get(path)
  if (cached && existsSync(cached.entry) && existsSync(`${cached.runtime}/Scripts/python.exe`)) return cached
  try {
    const text = readFileSync(path, 'utf8')
    const entry = /^set "NEXGEN_ENTRY=([^"%\r\n]+)"/m.exec(text)?.[1]
    const runtime = /^set "NEXGEN_RUNTIME=([^"%\r\n]+)"/m.exec(text)?.[1]
    if (!entry || !runtime) return null
    const found = { entry, runtime }
    known.set(path, found)
    return found
  } catch {
    return null
  }
}

const parent = (path: string): string => path.replace(/[\\/][^\\/]*$/, '')

/** Il Python del motore con il suo script, quando il launcher li dichiara e ci sono davvero. */
function direct(path: string, env: Env): { python: string; entry: string; root: string } | null {
  const launcher = readLauncher(path)
  if (!launcher) return null
  const sep = launcher.runtime.includes('\\') ? '\\' : '/'
  const python = [launcher.runtime, 'Scripts', 'python.exe'].join(sep)
  // Come il .cmd: AGENT_ENGINE_ROOT vince quando indica un motore che esiste.
  const other = env.AGENT_ENGINE_ROOT ? [env.AGENT_ENGINE_ROOT, 'scripts', 'nexgen_core', 'cli', '__init__.py'].join(sep) : ''
  const entry = other && existsSync(other) ? other : launcher.entry
  if (!existsSync(`${launcher.runtime}${sep}.provisioned`) || !existsSync(python) || !existsSync(entry)) return null
  return { python, entry, root: parent(parent(parent(parent(entry)))) }
}

/**
 * Cosa avviare per `path args`. Se il launcher non si legge o l'ambiente del motore non è pronto
 * resta cmd.exe, anche lui con la finestra nascosta: la riga è il percorso, già ripulito, più
 * argomenti di lettere e cifre.
 */
export function planLaunch(path: string, args: readonly string[], windows: boolean, env: Env): Launch {
  const hidden = { windowsHide: true as const, windowsVerbatimArguments: false, env }
  if (!windows || !/\.(cmd|bat)$/i.test(path)) return { file: path, args: [...args], options: hidden }
  const python = direct(path, env)
  if (python) {
    return { file: python.python, args: [python.entry, ...args], options: { ...hidden, env: { ...env, AGENT_ENGINE_ROOT: python.root } } }
  }
  return {
    file: 'cmd.exe',
    args: ['/d', '/s', '/c', `""${path}" ${args.join(' ')}"`],
    options: { ...hidden, windowsVerbatimArguments: true }
  }
}

export function start(plan: Launch) {
  return spawn(plan.file, plan.args, plan.options)
}

/** Ferma il comando e tutto quello che ha avviato: su Windows `kill` lascerebbe vivi i figli. */
export function stopTree(child: ReturnType<typeof start>, windows: boolean): void {
  if (!windows || child.pid === undefined) {
    child.kill()
    return
  }
  const killer = spawn('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true })
  killer.on('error', () => child.kill())
}
