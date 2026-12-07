// Quello che serve a un worker per parlare con il sistema: il transpiler di Orca toglie i tipi,
// quindi qui bastano le firme. Il worker gira in Node, con l'accesso dell'utente.
declare const process: {
  platform: string
  execPath: string
  cwd(): string
  env: Record<string, string | undefined>
  kill(pid: number, signal: number): boolean
}

declare module 'node:fs' {
  export function existsSync(path: string): boolean
  export function readFileSync(path: string, encoding: 'utf8'): string
  export function mkdirSync(path: string, options: { recursive: boolean }): void
  export function readdirSync(path: string, options: { recursive: boolean }): string[]
  // Solo per i test: la cartella temporanea con il `nexgen` finto.
  export function mkdtempSync(prefix: string): string
  export function writeFileSync(path: string, data: string, options?: { mode?: number }): void
  export function rmSync(path: string, options: { recursive: boolean; force: boolean }): void
}

declare module 'node:os' {
  export function tmpdir(): string
}

declare module 'node:path' {
  export function join(...parts: string[]): string
}

declare module 'node:child_process' {
  type Stream = { on(event: 'data', handler: (chunk: unknown) => void): unknown }
  type Child = {
    pid?: number
    stdout: Stream
    stderr: Stream
    kill(): unknown
    on(event: 'error', handler: (error: Error) => void): unknown
    on(event: 'close', handler: (code: number | null) => void): unknown
  }
  /** Mai con una shell: il file e gli argomenti vanno separati. */
  export function spawn(
    file: string,
    args: readonly string[],
    options: { windowsHide?: boolean; windowsVerbatimArguments?: boolean; env?: Record<string, string | undefined> }
  ): Child
}

declare function setTimeout(handler: () => void, ms: number): unknown
declare function clearTimeout(handle: unknown): void
