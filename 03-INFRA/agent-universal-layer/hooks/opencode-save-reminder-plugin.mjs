// NeXgen Engine -- OpenCode save reminder (V2 plugin contract; mechanism only, no policy).
//
// Deployed byte-for-byte as `index.mjs` of the plugin DIRECTORY
// `<opencode config>/plugins/nexgen-save-reminder/`, which OpenCode loads by itself. OpenCode has no
// end-of-turn hook, so this plugin carries the one reminder it can: when the session's context is
// about to be compacted, it adds one line asking the model to save what is durable and not yet
// saved. Whether it is on lives in the sidecar `nexgen-save-reminder.config.json` beside it, read
// on every call.
//
// The compaction hook's payload is not documented beyond its name (`ctx.session.hook("compaction")`),
// so the line is added to whichever list or text the payload carries, and a hook that does not take
// it, or a ctx without that method, leaves the session exactly as it was. It never throws.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const CONFIG_PATH = join(dirname(fileURLToPath(import.meta.url)), "nexgen-save-reminder.config.json");
const TEXT =
  "[KnowledgeVault] Your context is about to be summarized: first save to the Vault any durable fact " +
  "from this session that is not saved yet (a decision, a changed direction, a result that cost work), " +
  "and fix the notes it contradicts.";

function enabled() {
  try {
    return JSON.parse(readFileSync(CONFIG_PATH, "utf8")).enabled === true;
  } catch {
    return false;
  }
}

// The payload may be the event, or an (input, output) pair whose output is what OpenCode reads.
export function addReminder(...args) {
  for (const target of [args[1], args[0]]) {
    if (!target || typeof target !== "object") continue;
    for (const key of ["context", "instructions"]) {
      if (Array.isArray(target[key])) {
        target[key].push(TEXT);
        return true;
      }
    }
    if (typeof target.prompt === "string") {
      target.prompt += "\n\n" + TEXT;
      return true;
    }
  }
  return false;
}

export default {
  id: "nexgen-save-reminder",
  async setup(ctx) {
    try {
      await ctx.session.hook("compaction", async (...args) => {
        try {
          if (enabled()) addReminder(...args);
        } catch {
          // a reminder must never break a compaction
        }
      });
    } catch {
      // this OpenCode has no such hook: nothing to register
    }
  },
};
