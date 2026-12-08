// NeXgen Engine -- OpenCode save reminder (V2 plugin contract; mechanism only, no policy).
//
// Deployed byte-for-byte as `index.mjs` of the plugin DIRECTORY
// `<opencode config>/plugins/nexgen-save-reminder/`, which OpenCode loads by itself. OpenCode has no
// end-of-turn hook, so this plugin carries the one reminder it can: when the session's context is
// compacted, it adds one line to the summary request. That request cannot save anything (no tool
// runs there), so it asks the summary to list what is not saved yet: the list stays in context. Whether it is on lives in the sidecar `nexgen-save-reminder.config.json` beside it, read
// on every call.
//
// In OpenCode V2, `ctx.session.hook("compaction", (event) => ...)` receives a single mutable
// SessionContextHook event whose `system` is an array of `{ type: "text", text }` parts (verified
// against OpenCode 2.4.5 and opencode.ai/docs/build/plugins/server). Fallback keys (`context`,
// `instructions`, `prompt`) remain for older V1-shaped callers. It never throws.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const CONFIG_PATH = join(dirname(fileURLToPath(import.meta.url)), "nexgen-save-reminder.config.json");
const TEXT =
  "[KnowledgeVault] You are summarizing this session: end the summary with a list headed 'Not saved to the " +
  "Vault yet' naming every durable fact that is not saved (a decision, a changed direction, a result that cost " +
  "work), so it stays in context, and say there to save to the Vault each of them at the next turn.";

function enabled() {
  try {
    return JSON.parse(readFileSync(CONFIG_PATH, "utf8")).enabled === true;
  } catch {
    return false;
  }
}

// The payload may be the V2 event (`event.system`), or an (input, output) pair from older shapes.
export function addReminder(...args) {
  for (const target of [args[1], args[0]]) {
    if (!target || typeof target !== "object") continue;
    if (Array.isArray(target.system)) {
      target.system.push({ type: "text", text: TEXT });
      return true;
    }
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
