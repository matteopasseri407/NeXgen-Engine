// NeXgen Engine -- the local register of sessions that did real work and never saved it.
//
// One job: keep one small file per such session under `<stateDir>/unsaved-sessions/`, so that work
// is not lost in silence when the model ignores the reminder. No model is called and nothing of the
// session's content is kept: date, CLI, session id, working folder, number of tool calls and where
// the CLI keeps that session's log. A Vault write seen later in the same session removes the entry;
// `nexgen vault unsaved --done <id>` marks it closed, and it opens again only if the session then
// does another threshold of work. `nexgen_core/unsaved_sessions.py` reads these files.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

function kept(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

// `session`: {key, cli, id, cwd, transcript}; `work`: {calls, wrote}. It never throws: where the state
// folder cannot be written (a sandboxed hook) there is simply no entry.
export function noteSession(stateDir, session, work, threshold) {
  try {
    const dir = join(stateDir, "unsaved-sessions");
    const path = join(dir, `${session.key}.json`);
    if (work.wrote) {
      rmSync(path, { force: true });
      return;
    }
    if (work.calls < threshold) return;
    const before = kept(path);
    if (before && before.closed && work.calls < before.calls + threshold) return;
    const now = new Date().toISOString();
    mkdirSync(dir, { recursive: true });
    writeFileSync(path, JSON.stringify({
      id: session.key,
      cli: session.cli,
      session: session.id,
      cwd: session.cwd,
      calls: work.calls,
      transcript: session.transcript,
      since: before && !before.closed ? before.since : now,
      updated: now,
    }, null, 2) + "\n");
  } catch {
    // the register is a net under the reminder: it must never stop a CLI
  }
}
