// NeXgen Engine -- identifies Orca bot homes, which must not receive save reminders.
//
// One job: recognize a bot's working folder, shared by every hook.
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
