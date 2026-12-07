// Il peso del plugin sul PC: un comando del motore alla volta, e le letture riuscite restano in
// memoria per qualche minuto. Chi scrive qualcosa, o la persona con Rileggi, le butta via.

let tail: Promise<unknown> = Promise.resolve()

/** Mette il lavoro in coda: parte solo quando quello prima è finito, comunque sia finito. */
export function oneAtATime<T>(job: () => Promise<T>): Promise<T> {
  const next = tail.then(job, job)
  tail = next.catch(() => undefined)
  return next
}

export const READ_TTL_MS = 5 * 60_000

type Kept = { at: number; answer: Promise<{ ok: boolean }> }
const kept = new Map<string, Kept>()

/** La stessa lettura chiesta due volte, anche mentre è in corso, avvia un processo solo. */
export function remembered<T extends { ok: boolean }>(key: string, fresh: boolean, job: () => Promise<T>): Promise<T> {
  const old = kept.get(key)
  if (!fresh && old && Date.now() - old.at < READ_TTL_MS) return old.answer as Promise<T>
  const answer = job()
  const entry = { at: Date.now(), answer }
  kept.set(key, entry)
  void answer.then((result) => {
    // Un errore non si tiene: la prossima richiesta riprova.
    if (!result.ok && kept.get(key) === entry) kept.delete(key)
  })
  return answer
}

export function forgetReads(): void {
  kept.clear()
}
