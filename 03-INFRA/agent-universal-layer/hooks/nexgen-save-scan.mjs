// NeXgen Engine -- reads one session log and says how much work it holds and whether the Vault was written.
//
// One job: count the tool calls and say where the last write that SUCCEEDED stands among them, for the
// save reminder beside this file. A write that failed, a search that only names the tool, and a list of the
// available tools are not writes. A bot of Orca writing the memory in its own home is one: that is its
// memory, and the Vault keeps only what serves everyone. Each CLI keeps its own shape (one JSON object per line):
//   Claude Code: `message.content[]` with `tool_use`, answered by `tool_result` (`is_error`).
//   Codex: `payload` calls, and `item_completed` carrying an `McpToolCall` with its `status`.
//   Antigravity: `PLANNER_RESPONSE.tool_calls`, answered in order by the next steps (`status: ERROR`).
//   DeepSeek Harness: `tool/call`, `tool/result` and `tool/ptc-dispatch` (`isError`).
import { statSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, resolve } from "node:path";

const WRITE_TOOLS = /^(?:create_note|append_note|update_note|update_section)$/;
const DIRECT_WRITE = /vault[-_]library.*?(?:create_note|append_note|update_note|update_section)$/;
const VAULT_SERVER = /^vault[-_]library$/;
const GATEWAY = /lazy[-_]mcp/;
const GATEWAY_TOOL = /(?:^|[-_.])lazy_(?:call|mutate)$/;

// Tool calls, as each CLI writes them in its transcript.
const TOOL_CALL = /"type"\s*:\s*"(?:tool_use|function_call|custom_tool_call|local_shell_call)"|"toolCall"\s*:/g;
//: Claude Code repeats requests and tool lists in these rows, Codex the history kept by a summary:
//: counting them would count a call twice.
const NOT_A_TURN = new Set(["api-request-blob", "api-request-shape", "attachment", "compacted"]);
//: Antigravity steps that never answer a tool call.
const AGY_NOT_RESULTS = new Set([
  "PLANNER_RESPONSE", "USER_INPUT", "SYSTEM_MESSAGE", "EPHEMERAL_MESSAGE", "CHECKPOINT", "CONVERSATION_HISTORY",
]);

function unquote(value) {
  return typeof value === "string" ? value.replace(/^"+|"+$/g, "") : "";
}

function asObject(value) {
  if (value && typeof value === "object") return value;
  if (typeof value !== "string") return {};
  try {
    return JSON.parse(value) || {};
  } catch {
    return {};
  }
}

// `server`/`tool` of a call that went to a server: the Vault itself, or the Vault behind the lazy gateway.
function isServerWrite(server, tool, args) {
  if (VAULT_SERVER.test(server)) return WRITE_TOOLS.test(tool);
  if (!GATEWAY.test(server) || !GATEWAY_TOOL.test(tool)) return false;
  const inner = asObject(args);
  return VAULT_SERVER.test(unquote(inner.server)) && WRITE_TOOLS.test(unquote(inner.tool));
}

// A call known by its own name: `mcp__vault-library__append_note`, or the gateway's two forwarders.
export function isNamedWrite(name, args) {
  const own = unquote(name);
  if (DIRECT_WRITE.test(own)) return true;
  return GATEWAY_TOOL.test(own) && isServerWrite("lazy-mcp", own, args);
}

// --- a bot's own memory is a save too ---------------------------------------------
//: The files an Orca bot keeps its memory in, inside its own home: `MEMORY.md`, or a note under `memory/`.
const MEMORY_NAME = /(?:^|[\\/])(?:MEMORY\.md|memory[\\/][^\\/]+\.md)$/i;
//: The tools that write the file they name, each CLI in its own words.
const FILE_WRITERS = new Set([
  "Write", "Edit", "MultiEdit", "write", "edit", "write_file", "write_to_file", "edit_file",
  "replace_file_content", "multi_replace_file_content", "create_file", "str_replace_editor",
]);
//: The tools that run a command, and how a command writes a file: a redirection, `tee`, PowerShell's own verbs.
const SHELLS = new Set(["Bash", "bash", "shell", "local_shell", "exec_command", "run_command", "terminal", "PowerShell"]);
const SHELL_MEMORY_WRITE = /(?:>>?\s*|(?:tee|Add-Content|Set-Content|Out-File)\s+(?:-\w+\s+)*)["']?([^\s"'|;&<>]*?(?:MEMORY\.md|memory[\\/][^\s"'|;&<>]+\.md))/gi;

function isFile(path) {
  try {
    return statSync(path).isFile();
  } catch {
    return false; // a file that cannot be read is not a bot's marker
  }
}

// Whether `dir` is an Orca bot's home: Orca writes `bot.json` and `SOUL.md` there.
export function isBotHome(dir) {
  const home = unquote(dir);
  return Boolean(home) && isFile(join(home, "bot.json")) && isFile(join(home, "SOUL.md"));
}

// The bot home a file belongs to, from its own folder up to six: "" when it is in none.
function botHomeOf(file) {
  let dir = dirname(file);
  for (let up = 0; up < 6; up += 1) {
    if (isBotHome(dir)) return dir;
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return "";
}

// A path as a call names it: `~/` and `$HOME/` are this computer's home, a bare one belongs to the session.
const HOME_VAR = /^\$(?:\{HOME\}|HOME)[\\/]/i;

function pathOf(text, cwd) {
  const raw = unquote(text);
  if (/^~[\\/]/.test(raw)) return join(homedir(), raw.slice(2));
  const home = raw.match(HOME_VAR);
  if (home) return join(homedir(), raw.slice(home[0].length));
  return isAbsolute(raw) ? raw : resolve(cwd || ".", raw);
}

// The path of a file a call names, when that file is the memory of the bot it belongs to: "" otherwise.
function botMemoryFile(file, cwd) {
  const text = unquote(file);
  if (!MEMORY_NAME.test(text)) return "";
  const path = pathOf(text, cwd);
  return botHomeOf(path) ? path : "";
}

// A call that writes a bot's own memory: Write/Edit on one of those files, or a shell command that writes one.
export function isBotMemoryWrite(name, args, cwd) {
  const tool = unquote(name);
  const input = asObject(args);
  const base = unquote(cwd);
  if (FILE_WRITERS.has(tool)) {
    return Object.values(input).some((value) => typeof value === "string" && botMemoryFile(value, base) !== "");
  }
  if (!SHELLS.has(tool)) return false;
  const command = typeof input.command === "string" ? input.command : "";
  return [...command.matchAll(SHELL_MEMORY_WRITE)].some((match) => botMemoryFile(match[1], base) !== "");
}

// Whether this call is a save: a write through the Vault, or a bot's own memory in its own home.
function saves(name, args, cwd) {
  return isNamedWrite(name, args) || isBotMemoryWrite(name, args, cwd);
}

function isAntigravityWrite(call, cwd) {
  if (!call || typeof call !== "object") return false;
  const name = unquote(call.name);
  const args = asObject(call.args);
  if (name !== "call_mcp_tool") return saves(name, args, cwd);
  return isServerWrite(unquote(args.ServerName), unquote(args.ToolName), args.Arguments);
}

function antigravityStep(row, state, cwd) {
  if (row.type === "PLANNER_RESPONSE") {
    const calls = Array.isArray(row.tool_calls) ? row.tool_calls : [];
    state.calls += calls.length;
    state.pending = calls.map((call, at) => {
      const id = `agy-${row.step_index}-${at}`;
      if (isAntigravityWrite(call, cwd)) addWrite(state, id);
      return id;
    });
    return;
  }
  if (AGY_NOT_RESULTS.has(row.type)) return;
  const id = state.pending.shift();
  if (id && (row.status === "ERROR" || row.type === "ERROR_MESSAGE")) addFailure(state, id);
}

function claudeBlocks(content, state, cwd) {
  for (const block of content) {
    if (!block || typeof block !== "object") continue;
    if (block.type === "tool_use" && saves(block.name, block.input, cwd)) addWrite(state, block.id);
    if (block.type === "tool_result" && block.is_error === true) addFailure(state, block.tool_use_id);
  }
}

function codexPayload(payload, state, cwd) {
  const item = payload.item;
  if (item && item.type === "McpToolCall") {
    const failed = item.status !== "completed" || (item.result && item.result.isError === true);
    if (failed) addFailure(state, item.id);
    else if (isServerWrite(unquote(item.server), unquote(item.tool), item.arguments)) addWrite(state, item.id);
    return;
  }
  if (payload.type !== "function_call" && payload.type !== "custom_tool_call") return;
  const name = `${payload.namespace || ""}${payload.name || ""}`;
  if (saves(name, payload.arguments, cwd)) addWrite(state, payload.call_id);
}

//: How many writes and failed ids a scan keeps: it is saved between turns, so it must stay small.
const KEPT_WRITES = 20;
const KEPT_FAILURES = 50;

// Plain data on purpose: nexgen-save-resume.mjs saves it and picks the log up where it stopped.
export function newState() {
  return { calls: 0, writes: [], failed: [], pending: [] };
}

// A write stands where it was made among the calls, and counts until its own result says it failed.
function addWrite(state, id) {
  const key = typeof id === "string" && id ? id : `at-${state.calls}`;
  if (state.failed.includes(key) || state.writes.some((write) => write.id === key)) return;
  state.writes = [...state.writes, { id: key, at: state.calls }].slice(-KEPT_WRITES);
}

function addFailure(state, id) {
  if (typeof id !== "string" || !id) return;
  state.failed = [...state.failed, id].slice(-KEPT_FAILURES);
  state.writes = state.writes.filter((write) => write.id !== id);
}

// `sinceWrite`: the calls after the last successful write (all of them when there is none).
// `lastWrite`: that write's id, "" without one: it names the stretch the reminders are counted in.
export function workOf(state) {
  const last = state.writes[state.writes.length - 1];
  return {
    calls: state.calls,
    wrote: Boolean(last),
    sinceWrite: last ? Math.max(0, state.calls - last.at) : state.calls,
    lastWrite: last ? last.id : "",
  };
}

// One line of the log of Claude Code, Codex or Antigravity. `cwd` is the session's folder: a shell command
// that writes `MEMORY.md` by a bare name means the one of the bot it runs in.
export function feedLine(state, line, cwd = "") {
  if (!line) return;
  let row = null;
  if (line.startsWith("{")) {
    try {
      row = JSON.parse(line);
    } catch {
      row = null;
    }
  }
  if (row && (typeof row.step_index === "number" || row.type === "PLANNER_RESPONSE")) {
    antigravityStep(row, state, cwd);
    return;
  }
  if (row && NOT_A_TURN.has(row.type)) return;
  state.calls += (line.match(TOOL_CALL) || []).length;
  if (!row) return;
  if (row.message && Array.isArray(row.message.content)) claudeBlocks(row.message.content, state, cwd);
  if (row.payload && typeof row.payload === "object") codexPayload(row.payload, state, cwd);
  if (row.toolCall && saves(row.toolCall.name, row.toolCall.args, cwd)) addWrite(state, row.toolCall.id);
}

// One finished tool call, for a runtime that hands over its calls one by one instead of keeping a log.
export function feedTool(state, { id, name, args, failed, cwd = "" }) {
  state.calls += 1;
  if (failed) addFailure(state, id);
  else if (saves(name, args, cwd)) addWrite(state, id);
}

// A whole log at once.
export function scanTranscript(text, cwd = "") {
  const state = newState();
  for (const line of text.split(/\r?\n/)) feedLine(state, line, cwd);
  const { calls, wrote } = workOf(state);
  return { calls, wrote };
}

function harnessRow(row, state, cwd) {
  const data = row.data || {};
  if (row.type === "tool/call") {
    state.calls += 1;
    if (saves(data.name, data.arguments, cwd)) addWrite(state, data.callId);
  } else if (row.type === "tool/result") {
    const message = data.message || {};
    if (message.isError === true || data.error) addFailure(state, message.toolCallId);
  } else if (row.type === "tool/ptc-dispatch") {
    if (data.isError !== true && saves(data.name, data.arguments, cwd)) addWrite(state, data.subCallId);
  }
}

// DeepSeek Harness. `reminded` lists how many calls had run each time our reminder was in the log since
// the last successful write. `markers`: the phrases any of which is our reminder.
export function scanHarness(text, markers, cwd = "") {
  const state = newState();
  const reminded = new Set();
  for (const line of text.split("\n")) {
    if (line.includes('"hooks-claude-code"') && markers.some((marker) => line.includes(marker))) reminded.add(state.calls);
    if (!line.startsWith('{"type":"tool/')) continue;
    try {
      harnessRow(JSON.parse(line), state, cwd);
    } catch {
      // a half-written last line says nothing
    }
  }
  const last = state.writes[state.writes.length - 1];
  return { ...workOf(state), reminded: [...reminded].filter((at) => !last || at > last.at) };
}
