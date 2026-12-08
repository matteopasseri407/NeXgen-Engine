// NeXgen Engine -- the local register of sessions that did real work and never saved it.
//
// One job: keep one small file per such session under `<stateDir>/unsaved-sessions/`, so that work
// is not lost in silence when the model ignores the reminder. No model is called and nothing of the
// session's content is kept: date, CLI, session id, working folder, number of tool calls since the
// last save and where the CLI keeps that session's log. A successful Vault write closes the entry, and
// it opens again when the session then does another threshold of work. `nexgen vault unsaved --done
// <id>` marks it closed the same way. `nexgen_core/unsaved_sessions.py` reads these files.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

function kept(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

// `session`: {key, cli, id, cwd, transcript}; `work`: {sinceWrite, lastWrite}. It never throws: where the state
// folder cannot be written (a sandboxed hook) there is simply no entry.
export function noteSession(stateDir, session, work, threshold) {
  try {
    const dir = join(stateDir, "unsaved-sessions");
    const path = join(dir, `${session.key}.json`);
    if (work.sinceWrite < threshold) {
      if (work.lastWrite) rmSync(path, { force: true });
      return;
    }
    const stretch = work.lastWrite || undefined;
    const found = kept(path);
    // An entry from before the last write is about work that was saved: this one starts afresh.
    const before = found && found.stretch === stretch ? found : null;
    if (before && before.closed && work.sinceWrite < before.calls + threshold) return;
    const now = new Date().toISOString();
    mkdirSync(dir, { recursive: true });
    writeFileSync(path, JSON.stringify({
      id: session.key,
      cli: session.cli,
      session: session.id,
      cwd: session.cwd,
      calls: work.sinceWrite,
      stretch,
      transcript: session.transcript,
      since: before && !before.closed ? before.since : now,
      updated: now,
    }, null, 2) + "\n");
  } catch {
    // the register is a net under the reminder: it must never stop a CLI
  }
}
