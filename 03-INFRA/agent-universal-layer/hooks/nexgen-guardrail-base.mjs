// NeXgen Engine -- public base guardrail policy body (data-driven).
//
// Evaluates the Claude PreToolUse JSON payload against the base policy data file
// (nexgen-guardrail-base-policy.json, next to this file). An optional private overlay
// (nexgen-guardrail-base-overlay.json, deployed next to this file by the engine) can widen or
// restrict the base: overlay rules are evaluated first and, when they match, win.
// With no overlay the base policy applies as-is.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const BASE_POLICY = join(HERE, "nexgen-guardrail-base-policy.json");
const OVERLAY_POLICY = join(HERE, "nexgen-guardrail-base-overlay.json");

function readJson(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

function readStdin() {
  try {
    return readFileSync(0, "utf8");
  } catch {
    return "";
  }
}

function toolName(payload) {
  return typeof payload?.tool_name === "string" ? payload.tool_name : "";
}

function commandOf(payload) {
  const ti = payload?.tool_input;
  if (!ti || typeof ti !== "object") return "";
  if (typeof ti.command === "string") return ti.command;
  if (typeof ti.cmd === "string") return ti.cmd;
  return "";
}

function parseMcp(tool) {
  // Claude MCP names: mcp__<server>__<tool>
  const m = /^mcp__([^_]+(?:_[^_]+)*)__([\s\S]+)$/.exec(tool);
  if (m) return { server: m[1], tool: m[2] };
  return null;
}

function isShellTool(tool, payload) {
  if (tool === "Bash" || tool === "PowerShell" || tool === "run_command" || tool === "shell") return true;
  // Antigravity/OpenCode adapters normalize to Bash, but be tolerant.
  return commandOf(payload) !== "" && !parseMcp(tool);
}

function matchRegex(pattern, value) {
  if (typeof pattern !== "string" || pattern === "") return false;
  try {
    return new RegExp(pattern, "i").test(value);
  } catch {
    return false;
  }
}

function ruleMatches(rule, payload) {
  const tool = toolName(payload);
  const cmd = commandOf(payload);
  const mcp = parseMcp(tool);
  const match = rule?.match || {};

  if (rule.tool === "shell") {
    if (!isShellTool(tool, payload)) return false;
    if (match.command_regex) return matchRegex(match.command_regex, cmd);
    return false;
  }
  if (rule.tool === "mcp") {
    if (!mcp) {
      // also allow matching by raw tool_name for non-Claude MCP shapes
      if (match.tool_regex && matchRegex(match.tool_regex, tool)) {
        if (match.server_regex) return matchRegex(match.server_regex, "");
        return true;
      }
      return false;
    }
    if (match.server_regex && !matchRegex(match.server_regex, mcp.server)) return false;
    if (match.tool_regex && !matchRegex(match.tool_regex, mcp.tool)) return false;
    // server_regex or tool_regex must have matched something meaningful
    return Boolean(match.server_regex || match.tool_regex);
  }
  return false;
}

function levelDecision(level, policy) {
  const levels = (policy && policy.levels) || {};
  const v = levels[level];
  if (typeof v === "string") return v;
  if (v && typeof v === "object" && typeof v.decision === "string") return v.decision;
  if (level === "owner_yes") return "deny";
  return "allow";
}

function decide(payload, policy, overlay) {
  const overlayRules = Array.isArray(overlay?.rules) ? overlay.rules : [];
  for (const rule of overlayRules) {
    if (ruleMatches(rule, payload)) {
      return { level: rule.level || "trace", rule: rule.id || "overlay", source: "overlay", policy: overlay };
    }
  }
  const baseRules = Array.isArray(policy?.rules) ? policy.rules : [];
  for (const rule of baseRules) {
    if (ruleMatches(rule, payload)) {
      return { level: rule.level || "trace", rule: rule.id || "base", source: "base", policy };
    }
  }
  const def = (overlay && overlay.default_level) || (policy && policy.default_level) || "trace";
  return { level: def, rule: "default", source: overlay ? "overlay-default" : "base-default", policy: overlay || policy };
}

function reasonFor(decision, level, meta, policy, overlay) {
  if (decision === "allow") return "";
  if (level === "owner_yes") {
    return (overlay && overlay.owner_yes_reason) || (policy && policy.owner_yes_reason) || "NeXgen guardrail: owner confirmation required. Ask the owner for explicit yes in the Orca chat, then retry only after they confirm.";
  }
  if (decision === "ask") return `NeXgen guardrail: confirmation required (${meta.rule}).`;
  return `NeXgen guardrail: blocked by base policy (${meta.rule}).`;
}

function emit(decision, reason) {
  if (decision === "allow") return; // silence = allow, same contract as Claude body
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: decision,
      permissionDecisionReason: reason,
    },
  }));
}

function main() {
  const raw = readStdin();
  let payload = null;
  try { payload = JSON.parse(raw); } catch { payload = null; }
  if (payload === null) {
    // malformed input: no usable payload, let the adapter decide fail-closed
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "ask",
        permissionDecisionReason: "NeXgen guardrail: could not parse tool input.",
      },
    }));
    return;
  }
  const policy = readJson(BASE_POLICY);
  if (!policy) {
    // base policy missing/corrupt: fail closed (ask). The adapter will harden to deny in strict mode.
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "ask",
        permissionDecisionReason: "NeXgen guardrail: base policy missing or unreadable; refusing to run unchecked.",
      },
    }));
    return;
  }
  const overlay = readJson(OVERLAY_POLICY);
  const meta = decide(payload, policy, overlay);
  const decision = levelDecision(meta.level, meta.policy || policy);
  const reason = reasonFor(decision, meta.level, meta, policy, overlay);
  emit(decision, reason);
}

main();
