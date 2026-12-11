// NeXgen Engine -- identifies Orca sessions that must not receive save reminders.
//
// One job: distinguish a bot's working folder from an explicitly marked Orca worker session, shared by every hook.
import { statSync } from "node:fs";
import { join } from "node:path";

function isFile(path) {
  try {
    return statSync(path).isFile();
  } catch {
    return false;
  }
}

// Whether the working folder is an Orca bot home, marked by the two files Orca writes there.
export function isBotHome(dir) {
  return typeof dir === "string" && dir !== "" && isFile(join(dir, "bot.json")) && isFile(join(dir, "SOUL.md"));
}

// Orca marks worker processes explicitly; a matching name or folder alone is never enough.
export function isOrcaWorkerSession(env = process.env) {
  return Object.hasOwn(env, "ORCA_STRUCTURED_SESSION") || Object.hasOwn(env, "ORCA_AGENT_SESSION_ID");
}
