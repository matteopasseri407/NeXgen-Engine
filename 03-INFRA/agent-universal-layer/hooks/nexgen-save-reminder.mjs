#!/usr/bin/env node
// NeXgen Engine -- save reminder for Claude Code, Codex, Antigravity and DeepSeek Harness (mechanism only, no policy).
//
// Registered by the guard as the `command` of two hooks, with the CLI and the event as arguments:
//   node nexgen-save-reminder.mjs <claude|codex|antigravity> <stop>
//   node nexgen-save-reminder.mjs codex precompact
//   node nexgen-save-reminder.mjs dsh stop <the harness's sessions folder>
//   node nexgen-save-reminder.mjs <cli> selftest      (the doctor: says the script runs, changes nothing)
//
//   precompact: Codex only, one line on screen before the context is summarized. Claude Code is
//     asked after the summary instead (claude-vault-checkpoint.mjs): a line before it never reaches
//     the model in time, so a registration an older engine left there now answers nothing.
//   stop: two lines, repeated every REPEAT_EVERY further calls and at most MAX_REMINDERS times, and only when the session did real work (at least
//     `threshold` tool calls) and no vault write succeeded. The tool calls and writes in the transcript
//     the CLI names in its payload decide that (nexgen-save-scan.mjs). A CLI that names none gets silence.
//   DeepSeek Harness names no transcript and never says it is continuing: its own session log,
//     read-only, says how many tools ran and whether this session was already reminded.
//
// It is a reminder, never a gate: it only ever asks the model to look, and a session the CLI is
// itself continuing is left alone. Any failure exits 0 in silence
// so a broken hook can never stop a CLI. The settings live in the sidecar
// `nexgen-save-reminder.config.json` beside this file ({enabled, threshold, stateDir}), read on
// every call; without it, or with `enabled: false`, nothing is said.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as zlib from "node:zlib";
import { noteSession } from "./nexgen-save-ledger.mjs";
import { scanHarness, scanTranscript } from "./nexgen-save-scan.mjs";

const CONFIG_PATH = join(dirname(fileURLToPath(import.meta.url)), "nexgen-save-reminder.config.json");
const DEFAULT_THRESHOLD = 15;
//: After the first reminder: how many further calls with no write earn the next one, and the cap per session.
const REPEAT_EVERY = 30;
const MAX_REMINDERS = 4;
//: A phrase of STOP_TEXT: how a harness log shows this session was already reminded.
const MARKER = "wrote nothing to the Vault";

const COMPACT_TEXT =
  "[KnowledgeVault] Your context is about to be summarized: first save to the Vault any durable fact " +
  "from this session that is not saved yet (a decision, a changed direction, a result that cost work), " +
  "and fix the notes it contradicts.";
const STOP_TEXT =
  "[KnowledgeVault] This session did substantial work and wrote nothing to the Vault: check whether it " +
  "produced a decision, a changed direction or a result that cost work, and save it to its canonical note now.\n" +
  "If nothing durable came out of it, just say so in one line.";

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

// Who this session is: what its mark and its entry in the register are named by, and say.
function sessionOf(cli, payload, transcript) {
  const named = payload.session_id || payload.sessionId || payload.conversationId || payload.conversation_id;
  const id = typeof named === "string" && named ? named : createHash("sha1").update(transcript).digest("hex");
  const workspaces = Array.isArray(payload.workspacePaths) ? payload.workspacePaths : [];
  const cwd = typeof payload.cwd === "string" && payload.cwd ? payload.cwd : String(workspaces[0] || "");
  return { key: `${cli}-${id.replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 80)}`, cli, id, cwd, transcript };
}

// The session's mark keeps how many times it was reminded and at how many calls. It is written before
// the reminder is printed, so a CLI that cannot keep it hears nothing rather than one every turn.
function dueNow(config, key, calls) {
  try {
    const dir = join(config.stateDir, "save-reminder");
    mkdirSync(dir, { recursive: true });
    const mark = join(dir, key);
    if (!existsSync(mark)) {
      writeFileSync(mark, JSON.stringify({ warned: 1, calls }), { flag: "wx" });
      return true;
    }
    const kept = readFileSync(mark, "utf8");
    // An empty mark is an older engine's: that session was reminded once, count from here.
    const last = kept ? JSON.parse(kept) : { warned: 1, calls };
    const due = kept !== "" && last.warned < MAX_REMINDERS && calls >= last.calls + REPEAT_EVERY;
    if (due || !kept) writeFileSync(mark, JSON.stringify(due ? { warned: last.warned + 1, calls } : last));
    return due;
  } catch {
    return false;
  }
}

function thresholdOf(config) {
  return Number.isInteger(config.threshold) && config.threshold > 0 ? config.threshold : DEFAULT_THRESHOLD;
}

// DeepSeek Harness: its hook runs inside the agent's sandbox, where nothing of ours can be written,
// and its bridge names no transcript. The session's own log answers both questions: how much work,
// and whether this session was already reminded (our reminder is in it, signed by the bridge).
function dshLog(sessions, id) {
  const none = { file: "", text: "" };
  if (!sessions || typeof id !== "string" || !/^[A-Za-z0-9._-]+$/.test(id) || !zlib.zstdDecompressSync) return none;
  for (const project of readdirSync(sessions)) {
    const file = join(sessions, project, id, "session.v4.jsonl.zstd");
    if (existsSync(file)) return { file, text: zstdText(readFileSync(file)) };
  }
  return { file: "", text: "" };
}

// The log is frames appended one after another, and Node 22 stops at the end of the first: one call per frame.
function zstdText(data) {
  const parts = [];
  for (let at = 0; at < data.length;) {
    const { buffer, engine } = zlib.zstdDecompressSync(data.subarray(at), { info: true });
    parts.push(buffer);
    if (!engine.bytesWritten) break;
    at += engine.bytesWritten;
  }
  return Buffer.concat(parts).toString("utf8");
}

// The harness's own log is its mark: it holds each reminder and how many calls had run by then.
function dshStop(config, payload, sessions) {
  const log = dshLog(sessions, payload.session_id);
  const { calls, wrote, reminded } = scanHarness(log.text, MARKER);
  if (log.file) noteSession(config.stateDir, sessionOf("dsh", payload, log.file), { calls, wrote }, thresholdOf(config));
  if (wrote || calls < thresholdOf(config) || reminded.length >= MAX_REMINDERS) return "";
  if (reminded.length && calls < Math.max(...reminded) + REPEAT_EVERY) return "";
  return JSON.stringify({ decision: "block", reason: STOP_TEXT }) + "\n";
}

function sessionWork(payload) {
  const transcript = payload.transcript_path || payload.transcriptPath;
  if (typeof transcript !== "string" || !transcript) return null;
  try {
    return { transcript, ...scanTranscript(readFileSync(transcript, "utf8")) };
  } catch {
    return null;
  }
}

function precompact(cli) {
  if (cli === "codex") return JSON.stringify({ systemMessage: COMPACT_TEXT }) + "\n";
  return "";
}

function stop(cli, config, payload) {
  const work = sessionWork(payload);
  if (!work) return "";
  const session = sessionOf(cli, payload, work.transcript);
  // Noted before anything is said, continuation included: that is where a save asked for lands.
  noteSession(config.stateDir, session, work, thresholdOf(config));
  if (payload.stop_hook_active === true || payload.continuationActive === true) return "";
  if (work.wrote || work.calls < thresholdOf(config) || !dueNow(config, session.key, work.calls)) return "";
  const answer = cli === "antigravity"
    ? { decision: "continue", reason: STOP_TEXT }
    : { decision: "block", reason: STOP_TEXT };
  return JSON.stringify(answer) + "\n";
}

try {
  const [cli, event, sessions] = process.argv.slice(2);
  const config = loadConfig();
  if (event === "selftest") {
    process.stdout.write(JSON.stringify({ ok: config !== null }) + "\n");
  } else if (config && ["claude", "codex", "antigravity", "dsh"].includes(cli)) {
    const payload = readStdin();
    const out = cli === "dsh" ? (event === "stop" ? dshStop(config, payload, sessions) : "")
      : event === "precompact" ? precompact(cli) : event === "stop" ? stop(cli, config, payload) : "";
    if (out) process.stdout.write(out);
  }
} catch {
  // a reminder must never stop a CLI
}
process.exit(0);
