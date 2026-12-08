// NeXgen Engine -- reads one session log and says how much work it holds and whether the Vault was written.
//
// One job: count the tool calls and decide whether at least one Vault write SUCCEEDED, for the save
// reminder beside this file. A write that failed, a search that only names the tool, and a list of the
// available tools are not writes. Each CLI keeps its own shape (one JSON object per line):
//   Claude Code: `message.content[]` with `tool_use`, answered by `tool_result` (`is_error`).
//   Codex: `payload` calls, and `item_completed` carrying an `McpToolCall` with its `status`.
//   Antigravity: `PLANNER_RESPONSE.tool_calls`, answered in order by the next steps (`status: ERROR`).
//   DeepSeek Harness: `tool/call`, `tool/result` and `tool/ptc-dispatch` (`isError`).
const WRITE_TOOLS = /^(?:create_note|append_note|update_note|update_section)$/;
const DIRECT_WRITE = /vault[-_]library.*?(?:create_note|append_note|update_note|update_section)$/;
const VAULT_SERVER = /^vault[-_]library$/;
const GATEWAY = /lazy[-_]mcp/;
const GATEWAY_TOOL = /(?:^|[-_.])lazy_(?:call|mutate)$/;

// Tool calls, as each CLI writes them in its transcript.
const TOOL_CALL = /"type"\s*:\s*"(?:tool_use|function_call|custom_tool_call|local_shell_call)"|"toolCall"\s*:/g;
//: Claude Code repeats requests and tool lists in these rows: counting them would count a call twice.
const NOT_A_TURN = new Set(["api-request-blob", "api-request-shape", "attachment"]);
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
function isNamedWrite(name, args) {
  const own = unquote(name);
  if (DIRECT_WRITE.test(own)) return true;
  return GATEWAY_TOOL.test(own) && isServerWrite("lazy-mcp", own, args);
}

function isAntigravityWrite(call) {
  if (!call || typeof call !== "object") return false;
  const name = unquote(call.name);
  const args = asObject(call.args);
  if (name !== "call_mcp_tool") return isNamedWrite(name, args);
  return isServerWrite(unquote(args.ServerName), unquote(args.ToolName), args.Arguments);
}

function antigravityStep(row, state) {
  if (row.type === "PLANNER_RESPONSE") {
    const calls = Array.isArray(row.tool_calls) ? row.tool_calls : [];
    state.calls += calls.length;
    state.pending = calls.map((call, at) => {
      const id = `agy-${row.step_index}-${at}`;
      if (isAntigravityWrite(call)) state.writes.add(id);
      return id;
    });
    return;
  }
  if (AGY_NOT_RESULTS.has(row.type)) return;
  const id = state.pending.shift();
  if (id && (row.status === "ERROR" || row.type === "ERROR_MESSAGE")) state.failed.add(id);
}

function claudeBlocks(content, state) {
  for (const block of content) {
    if (!block || typeof block !== "object") continue;
    if (block.type === "tool_use" && isNamedWrite(block.name, block.input)) state.writes.add(block.id || block);
    if (block.type === "tool_result" && block.is_error === true) state.failed.add(block.tool_use_id);
  }
}

function codexPayload(payload, state) {
  const item = payload.item;
  if (item && item.type === "McpToolCall") {
    const failed = item.status !== "completed" || (item.result && item.result.isError === true);
    if (failed) state.failed.add(item.id);
    else if (isServerWrite(unquote(item.server), unquote(item.tool), item.arguments)) state.writes.add(item.id || item);
    return;
  }
  if (payload.type !== "function_call" && payload.type !== "custom_tool_call") return;
  const name = `${payload.namespace || ""}${payload.name || ""}`;
  if (isNamedWrite(name, payload.arguments)) state.writes.add(payload.call_id || payload);
}

function newState() {
  return { calls: 0, writes: new Set(), failed: new Set(), pending: [] };
}

function summary(state) {
  return { calls: state.calls, wrote: [...state.writes].some((id) => !state.failed.has(id)) };
}

// The log of Claude Code, Codex and Antigravity.
export function scanTranscript(text) {
  const state = newState();
  for (const line of text.split(/\r?\n/)) {
    if (!line) continue;
    let row = null;
    if (line.startsWith("{")) {
      try {
        row = JSON.parse(line);
      } catch {
        row = null;
      }
    }
    if (row && (typeof row.step_index === "number" || row.type === "PLANNER_RESPONSE")) {
      antigravityStep(row, state);
      continue;
    }
    if (row && NOT_A_TURN.has(row.type)) continue;
    state.calls += (line.match(TOOL_CALL) || []).length;
    if (!row) continue;
    if (row.message && Array.isArray(row.message.content)) claudeBlocks(row.message.content, state);
    if (row.payload && typeof row.payload === "object") codexPayload(row.payload, state);
    if (row.toolCall && isNamedWrite(row.toolCall.name, row.toolCall.args)) state.writes.add(row.toolCall);
  }
  return summary(state);
}

function harnessRow(row, state) {
  const data = row.data || {};
  if (row.type === "tool/call") {
    state.calls += 1;
    if (isNamedWrite(data.name, data.arguments)) state.writes.add(data.callId || data);
  } else if (row.type === "tool/result") {
    const message = data.message || {};
    if (message.isError === true || data.error) state.failed.add(message.toolCallId);
  } else if (row.type === "tool/ptc-dispatch") {
    if (data.isError !== true && isNamedWrite(data.name, data.arguments)) state.writes.add(data.subCallId || data);
  }
}

// DeepSeek Harness. `reminded` lists how many calls had run each time our reminder was already in the log.
export function scanHarness(text, marker) {
  const state = newState();
  const reminded = new Set();
  for (const line of text.split("\n")) {
    if (line.includes('"hooks-claude-code"') && line.includes(marker)) reminded.add(state.calls);
    if (!line.startsWith('{"type":"tool/')) continue;
    try {
      harnessRow(JSON.parse(line), state);
    } catch {
      // a half-written last line says nothing
    }
  }
  return { ...summary(state), reminded: [...reminded] };
}
