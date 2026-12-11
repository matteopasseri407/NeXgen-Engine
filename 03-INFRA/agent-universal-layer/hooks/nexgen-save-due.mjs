// NeXgen Engine -- when a session is due a save reminder.
//
// One job: the rule every runtime shares. Calls are counted since the last successful Vault write: the
// first reminder at `threshold`, another every REPEAT_EVERY further calls, MAX_REMINDERS at most; a
// write starts the count and the number of reminders again. Forty calls is work worth one sentence, and
// the reminder is repeated as rarely as it is first given.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export const DEFAULT_THRESHOLD = 40;
export const REPEAT_EVERY = 40;
export const MAX_REMINDERS = 4;

export function thresholdOf(config) {
  return Number.isInteger(config.threshold) && config.threshold > 0 ? config.threshold : DEFAULT_THRESHOLD;
}

// The session's mark keeps how many times it was reminded in this stretch and at how many calls. It is
// written before the reminder is given, so a CLI that cannot keep it hears nothing rather than one
// every turn. `work`: {sinceWrite, lastWrite}.
export function dueNow(config, key, work) {
  try {
    if (work.sinceWrite < thresholdOf(config)) return false;
    const dir = join(config.stateDir, "save-reminder");
    mkdirSync(dir, { recursive: true });
    const mark = join(dir, key);
    const stretch = work.lastWrite || undefined;
    const first = JSON.stringify({ warned: 1, calls: work.sinceWrite, stretch });
    if (!existsSync(mark)) {
      writeFileSync(mark, first, { flag: "wx" });
      return true;
    }
    const kept = readFileSync(mark, "utf8");
    // An empty mark is an older engine's: that session was reminded once, count from here.
    if (!kept) {
      writeFileSync(mark, first);
      return false;
    }
    const last = JSON.parse(kept);
    if (last.stretch !== stretch) {
      writeFileSync(mark, first);
      return true;
    }
    const due = last.warned < MAX_REMINDERS && work.sinceWrite >= last.calls + REPEAT_EVERY;
    if (due) writeFileSync(mark, JSON.stringify({ warned: last.warned + 1, calls: work.sinceWrite, stretch }));
    return due;
  } catch {
    return false;
  }
}
