// Quello che serve a un worker per parlare con il sistema: il transpiler di Orca toglie i tipi,
// quindi qui bastano le firme. Il worker gira in Node, con l'accesso dell'utente.
declare const process: {
  platform: string
  env: Record<string, string | undefined>
}

declare module 'node:fs' {
  export function existsSync(path: string): boolean
  export function readFileSync(path: string, encoding: 'utf8'): string
}

declare module 'node:child_process' {
  export function execFile(
    file: string,
    args: readonly string[],
    options: {
      timeout?: number
      maxBuffer?: number
      windowsHide?: boolean
    },
    callback: (error: Error | null, stdout: string, stderr: string) => void
  ): unknown
  export function exec(
    command: string,
    options: { timeout?: number; maxBuffer?: number; windowsHide?: boolean },
    callback: (error: Error | null, stdout: string, stderr: string) => void
  ): unknown
}
