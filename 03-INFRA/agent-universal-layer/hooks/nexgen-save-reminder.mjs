#!/usr/bin/env node
// NeXgen Engine -- save reminder for Claude Code, Codex, Antigravity and DeepSeek Harness (mechanism only, no policy).
//
// Registered by the guard as the `command` of two hooks, with the CLI and the event as arguments:
//   node nexgen-save-reminder.mjs <claude|codex|antigravity> <stop>
//   node nexgen-save-reminder.mjs codex precompact
//   node nexgen-save-reminder.mjs dsh stop <the harness's sessions folder>
//   node nexgen-save-reminder.mjs <cli> selftest      (the doctor: says the script runs, changes nothing)
//
//   precompact: before the context is summarized, Claude Code and Codex. The session is marked, so the
//     first `stop` after that summary asks once to save when no vault write succeeded since it (never
//     while the CLI is already continuing because of a hook). On stdout: Claude Code takes plain text as
//     instructions for the summary; Codex ignores plain text and only shows a `systemMessage` on screen.
//   stop: one sentence when the session did real work (at least `threshold` tool calls) since its last
//     successful vault write, or since its start; repeated as nexgen-save-due.mjs says. The tool calls and
//     writes in the transcript the CLI names in its payload decide that (nexgen-save-scan.mjs, read from
//     where the last call stopped, nexgen-save-resume.mjs). A CLI that names none gets silence.
//   Bot chats (a working folder with `bot.json` and `SOUL.md`) never get a save reminder, including after a summary.
//   DeepSeek Harness names no transcript and never says it is continuing: its own session log,
//     read-only, says how many tools ran and whether this session was already reminded.
//
// What it says comes from the sidecar: one short sentence, since a person may read it in the chat.
// It is a reminder, never a gate: it only ever asks the model to look, and a session the CLI is
// itself continuing is left alone. Any failure exits 0 in silence
// so a broken hook can never stop a CLI. The settings live in the sidecar
// `nexgen-save-reminder.config.json` beside this file ({enabled, threshold, stateDir, texts}), read on
// every call; without it, or with `enabled: false`, nothing is said.
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as zlib from "node:zlib";
import { dueNow, MAX_REMINDERS, REPEAT_EVERY, thresholdOf } from "./nexgen-save-due.mjs";
import { noteSession } from "./nexgen-save-ledger.mjs";
import { readWork, saveKept } from "./nexgen-save-resume.mjs";
import { isBotHome, scanHarness } from "./nexgen-save-scan.mjs";

const CONFIG_PATH = join(dirname(fileURLToPath(import.meta.url)), "nexgen-save-reminder.config.json");
//: A phrase of the reminder older engines gave: a harness log that holds it was already reminded.
const OLD_MARKER = "wrote nothing to the Vault";

// What to say, from the sidecar (the engine writes it in its own language). Without it, nothing is said.
function textOf(config, key) {
  const text = config.texts && config.texts[key];
  return typeof text === "string" ? text : "";
}

function loadConfig() {
  try {
    const config = JSON.parse(readFileSync(CONFIG_PATH, "utf8"));
    return config && (config.enabled === true || config.cleanup === true) ? config : null;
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
  const cwd = typeof payload.cwd === "string" && payload.cwd ? payload.cwd : String(workspaces[0] || process.cwd());
  return { key: `${cli}-${id.replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 80)}`, cli, id, cwd, transcript };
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
  const reason = textOf(config, "stop");
  const cwd = String(payload.cwd || process.cwd());
  const work = scanHarness(log.text, [reason, OLD_MARKER].filter(Boolean), cwd);
  if (log.file) noteSession(config.stateDir, sessionOf("dsh", payload, log.file), work, thresholdOf(config));
  // Bot chats never receive save reminders, including after a summary.
  if (isBotHome(cwd)) return "";
  if (work.sinceWrite < thresholdOf(config) || work.reminded.length >= MAX_REMINDERS) return "";
  if (work.reminded.length && work.calls < Math.max(...work.reminded) + REPEAT_EVERY) return "";
  return reason ? JSON.stringify({ decision: "block", reason }) + "\n" : "";
}

// The session the payload describes and the work its log holds; null without a log that can be read.
function sessionWork(cli, config, payload) {
  const transcript = payload.transcript_path || payload.transcriptPath;
  if (typeof transcript !== "string" || !transcript) return null;
  try {
    const session = sessionOf(cli, payload, transcript);
    return { session, ...readWork(config.stateDir, session.key, transcript, session.cwd) };
  } catch {
    return null;
  }
}

// Marks the session as summarized, with the last write it had by then.
function precompact(cli, config, payload) {
  if (cli !== "claude" && cli !== "codex") return "";
  const found = sessionWork(cli, config, payload);
  if (found && isBotHome(found.session.cwd)) return "";
  if (found) {
    const compact = { lastWrite: found.work.lastWrite };
    saveKept(config.stateDir, found.session.key, { ...found.kept, compact });
  }
  // Codex shows a `systemMessage` to the person and gives it to no model, so it says what will happen.
  const text = textOf(config, cli === "codex" ? "compactNotice" : "summary");
  if (!text) return "";
  return cli === "codex" ? JSON.stringify({ systemMessage: text }) + "\n" : text + "\n";
}

// Once per summary: the mark is taken away before anything is said, and where that fails nothing is.
function afterSummary(config, found) {
  const { compact, ...kept } = found.kept;
  if (!compact || !saveKept(config.stateDir, found.session.key, kept)) return false;
  return compact.lastWrite === found.work.lastWrite;
}

function stop(cli, config, payload) {
  const found = sessionWork(cli, config, payload);
  if (!found) return "";
  const { session, work } = found;
  // Noted before anything is said, continuation included: that is where a save asked for lands.
  noteSession(config.stateDir, session, work, thresholdOf(config));
  if (payload.stop_hook_active === true || payload.continuationActive === true) return "";
  // Bot chats never receive save reminders, including after a summary.
  if (isBotHome(session.cwd)) return "";
  const due = afterSummary(config, found) ? "afterSummary" : dueNow(config, session.key, work) ? "stop" : "";
  const reason = textOf(config, due);
  if (!reason) return "";
  const answer = { decision: cli === "antigravity" ? "continue" : "block", reason };
  return JSON.stringify(answer) + "\n";
}

try {
  const [cli, event, sessions] = process.argv.slice(2);
  const config = loadConfig();
  if (event === "selftest") {
    process.stdout.write(JSON.stringify({ ok: config !== null && config.enabled === true }) + "\n");
  } else if (config && ["claude", "codex", "antigravity", "dsh"].includes(cli)) {
    if (event === "stop") await import("./nexgen-worker.mjs").then((worker) => worker.workerHook(config, true), () => {});
    const payload = readStdin();
    const out = !config.enabled ? "" : cli === "dsh" ? (event === "stop" ? dshStop(config, payload, sessions) : "")
      : event === "precompact" ? precompact(cli, config, payload) : event === "stop" ? stop(cli, config, payload)
      : "";
    if (out) process.stdout.write(out);
  }
} catch {
  // a reminder must never stop a CLI
}
process.exit(0);
