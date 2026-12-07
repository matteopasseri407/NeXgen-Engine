#!/usr/bin/env node
// NeXgen Engine -- save reminder for Claude Code, Codex and Antigravity (mechanism only, no policy).
//
// Registered by the guard as the `command` of two hooks, with the CLI and the event as arguments:
//   node nexgen-save-reminder.mjs <claude|codex|antigravity> <stop|precompact>
//
//   precompact: one line before the context is summarized, asking the model to save what is
//     durable and not saved yet.
//   stop: at most once per session, two lines, and only when the session did real work (at least
//     `threshold` tool calls) and wrote nothing to the vault. Two text searches over the transcript
//     the CLI names in its payload decide that; no parser. A CLI that names none gets silence.
//
// It is a reminder, never a gate: it only ever asks the model to look, and a session it already
// reminded, or one the CLI is itself continuing, is left alone. Any failure exits 0 in silence
// so a broken hook can never stop a CLI. The settings live in the sidecar
// `nexgen-save-reminder.config.json` beside this file ({enabled, threshold, stateDir}), read on
// every call; without it, or with `enabled: false`, nothing is said.
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const CONFIG_PATH = join(dirname(fileURLToPath(import.meta.url)), "nexgen-save-reminder.config.json");
const DEFAULT_THRESHOLD = 15;

const COMPACT_TEXT =
  "[KnowledgeVault] Your context is about to be summarized: first save to the Vault any durable fact " +
  "from this session that is not saved yet (a decision, a changed direction, a result that cost work), " +
  "and fix the notes it contradicts.";
const STOP_TEXT =
  "[KnowledgeVault] This session did substantial work and wrote nothing to the Vault: check whether it " +
  "produced a decision, a changed direction or a result that cost work, and save it to its canonical note now.\n" +
  "If nothing durable came out of it, just say so in one line.";

// Tool calls, as each CLI writes them in its transcript (one JSON object per line).
const TOOL_CALL = /"type"\s*:\s*"(?:tool_use|function_call|custom_tool_call|local_shell_call)"|"toolCall"\s*:/g;
// A write is a call whose own `name` is a vault-library write tool: a mention in a message or
// a list of available tools carries no `"name":` of its own beside it.
const VAULT_WRITE = /"(?:name|tool|tool_name|toolName)"\s*:\s*"[^"]*vault-library[^"]*(?:create_note|append_note|update_note|update_section)"/;

function loadConfig() {
  try {
    const config = JSON.parse(readFileSync(CONFIG_PATH, "utf8"));
    return config && config.enabled === true ? config : null;
  } catch {
    return null;
  }
}

function readStdin() {
  try {
    return JSON.parse(readFileSync(0, "utf8") || "{}") || {};
  } catch {
    return {};
  }
}

function sessionKey(cli, payload, transcript) {
  const id = payload.session_id || payload.sessionId || payload.conversationId || payload.conversation_id;
  const raw = typeof id === "string" && id ? id : createHash("sha1").update(transcript).digest("hex");
  return `${cli}-${raw.replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 80)}`;
}

// The placeholder is the "once": created before the reminder is printed, so a CLI that cannot
// keep it hears nothing rather than the same reminder every turn.
function claimSession(config, key) {
  try {
    const dir = join(config.stateDir, "save-reminder");
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, key), "", { flag: "wx" });
    return true;
  } catch {
    return false;
  }
}

function substantialAndUnsaved(config, payload) {
  const transcript = payload.transcript_path || payload.transcriptPath;
  if (typeof transcript !== "string" || !transcript) return null;
  let text;
  try {
    text = readFileSync(transcript, "utf8");
  } catch {
    return null;
  }
  const threshold = Number.isInteger(config.threshold) && config.threshold > 0 ? config.threshold : DEFAULT_THRESHOLD;
  const calls = (text.match(TOOL_CALL) || []).length;
  return calls >= threshold && !VAULT_WRITE.test(text) ? transcript : null;
}

function precompact(cli) {
  if (cli === "claude") return COMPACT_TEXT + "\n";
  if (cli === "codex") return JSON.stringify({ systemMessage: COMPACT_TEXT }) + "\n";
  return "";
}

function stop(cli, config, payload) {
  if (payload.stop_hook_active === true || payload.continuationActive === true) return "";
  const transcript = substantialAndUnsaved(config, payload);
  if (!transcript || !claimSession(config, sessionKey(cli, payload, transcript))) return "";
  const answer = cli === "antigravity"
    ? { decision: "continue", reason: STOP_TEXT }
    : { decision: "block", reason: STOP_TEXT };
  return JSON.stringify(answer) + "\n";
}

try {
  const [cli, event] = process.argv.slice(2);
  const config = loadConfig();
  if (config && ["claude", "codex", "antigravity"].includes(cli)) {
    const payload = readStdin();
    const out = event === "precompact" ? precompact(cli) : event === "stop" ? stop(cli, config, payload) : "";
    if (out) process.stdout.write(out);
  }
} catch {
  // a reminder must never stop a CLI
}
process.exit(0);
