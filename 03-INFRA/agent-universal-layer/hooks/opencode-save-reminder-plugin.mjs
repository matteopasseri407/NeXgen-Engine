// NeXgen Engine -- OpenCode save reminder (V2 plugin contract; mechanism only, no policy).
//
// Deployed byte-for-byte as `index.mjs` of the plugin DIRECTORY
// `<opencode config>/plugins/nexgen-save-reminder/`, which OpenCode loads by itself, with the modules
// it shares with the other CLIs' reminder beside it. It does three things, all without a model call:
//   compaction: adds one line to the summary request. No tool runs there, so it asks the summary to
//     list what is not saved yet: the list stays in context.
//   every tool call (`tool` hook `execute.after`): counts it, and sees a Vault write that succeeded.
//   end of a turn (`session.idle`, `session.execution.*` on `ctx.event`): notes the session in the register
//     of unsaved ones and, when due, attaches a `session.instructions` entry: OpenCode announces it at the
//     next step without queuing a turn. The entry leaves at the next successful write.
// Whether it is on lives in the sidecar `nexgen-save-reminder.config.json` beside it, read on every call.
//
// Contract checked against the OpenCode V2 plugin reference and the types of @opencode/plugin 2.4.6:
// `ctx.session.hook("compaction")` receives one mutable event whose `system` is an array of
// `{ type: "text", text }` parts (fallback keys remain for older V1-shaped callers). It never throws.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { dueNow, thresholdOf } from "./nexgen-save-due.mjs";
import { noteSession } from "./nexgen-save-ledger.mjs";
import { loadKept, saveKept } from "./nexgen-save-resume.mjs";
import { feedTool, newState, workOf } from "./nexgen-save-scan.mjs";

const CONFIG_PATH = join(dirname(fileURLToPath(import.meta.url)), "nexgen-save-reminder.config.json");
const ENTRY = "nexgen-save-reminder";
const TURN_ENDS = new Set([
  "session.idle", "session.execution.succeeded", "session.execution.failed", "session.execution.interrupted",
]);
const TEXT =
  "[KnowledgeVault] You are summarizing this session: end the summary with a list headed 'Not saved to the " +
  "Vault yet' naming every durable fact that is not saved (a decision, a changed direction, a result that cost " +
  "work), so it stays in context, and say there to save to the Vault each of them at the next turn.";

const STOP_TEXT = (calls) =>
  `[KnowledgeVault] ${calls} tool calls in this session wrote nothing to the Vault since its last save (or its ` +
  "start): check whether that work produced a decision, a changed direction or a result that cost work, and save " +
  "it to its canonical note now. If nothing durable came out of it, just say so in one line.";

function config() {
  try {
    const read = JSON.parse(readFileSync(CONFIG_PATH, "utf8"));
    return read && read.enabled === true ? read : null;
  } catch {
    return null;
  }
}

const keyOf = (sessionID) => `opencode-${String(sessionID).replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 80)}`;

async function countCall(ctx, event) {
  const settings = config();
  if (!settings || !settings.stateDir || !event || !event.sessionID) return;
  const key = keyOf(event.sessionID);
  const kept = loadKept(settings.stateDir, key);
  const scan = kept.scan || newState();
  const before = workOf(scan).lastWrite;
  feedTool(scan, { id: event.id, name: event.tool, args: event.input, failed: event.status === "error" });
  const saved = workOf(scan).lastWrite !== before;
  saveKept(settings.stateDir, key, { ...kept, scan, reminded: saved ? false : kept.reminded });
  if (saved && kept.reminded) {
    await ctx.session.instructions.entry.remove({ sessionID: event.sessionID, key: ENTRY });
  }
}

// A subagent's session ends inside its parent's turn: it is not a session anyone can distil on its own.
async function isChild(ctx, sessionID) {
  try {
    const info = await ctx.session.get({ sessionID });
    return Boolean(info && (info.parentID || (info.data && info.data.parentID)));
  } catch {
    return false;
  }
}

async function turnEnded(ctx, event) {
  const settings = config();
  const sessionID = (event.data || event.properties || {}).sessionID;
  if (!settings || !settings.stateDir || !sessionID) return;
  const key = keyOf(sessionID);
  const kept = loadKept(settings.stateDir, key);
  if (!kept.scan || await isChild(ctx, sessionID)) return;
  const work = workOf(kept.scan);
  const cwd = String((event.location && event.location.directory) || "");
  // OpenCode keeps a session in its own database, not in a file: the entry names the session only.
  noteSession(settings.stateDir, { key, cli: "opencode", id: sessionID, cwd, transcript: "" }, work, thresholdOf(settings));
  const entries = ctx.session.instructions && ctx.session.instructions.entry;
  if (!entries || !dueNow(settings, key, work)) return;
  saveKept(settings.stateDir, key, { ...kept, reminded: true });
  await entries.put({ sessionID, key: ENTRY, value: STOP_TEXT(work.sinceWrite) });
}

async function quietly(work) {
  try {
    await work();
  } catch {
    // a reminder must never break a session
  }
}

// Returns the cleanup that stops listening, or nothing where this OpenCode has no event stream.
function listen(ctx) {
  if (!ctx.event || !ctx.event.subscribe) return undefined;
  const controller = new AbortController();
  void quietly(async () => {
    for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
      if (event && TURN_ENDS.has(event.type)) await quietly(() => turnEnded(ctx, event));
    }
  });
  return () => controller.abort();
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
  // Each part registers on its own: an OpenCode without one of them keeps the others.
  async setup(ctx) {
    await quietly(() => ctx.session.hook("compaction", async (...args) => {
      await quietly(() => {
        if (config()) addReminder(...args);
      });
    }));
    await quietly(() => ctx.tool.hook("execute.after", async (event) => {
      await quietly(() => countCall(ctx, event));
    }));
    return listen(ctx);
  },
};
