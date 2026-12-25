#!/usr/bin/env node
// Canonical Claude Code hook for the user's KnowledgeVault.
// Universal across machines: lives in the vault, deployed by agent-sync to the Claude runtime
// (~/.claude/) and wired into ~/.claude/settings.json on every OS.
//
// One event, one script:
//   SessionStart (source resume|compact): inject a short briefing so a reloaded/compacted
//     session re-grounds in the vault instead of guessing. After a summary on Claude Code it also
//     asks to save: before the summary the text reaches only whoever writes it, not the model.
//
// No TEXT is written here: both sentences come from the sidecar the engine writes beside this
// script, in its language. Without a sidecar the briefing is the English data file
// `vault-briefing.txt` beside this script, or else the copy the installed engine carries.
//
// The hook only injects context; the actual write still needs the model. It never blocks,
// never writes, never prints secrets. On any error it exits 0 silently (must not break
// sessions).
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { isBotHome } from "./nexgen-save-session.mjs";

const BRIEFING_NAME = "vault-briefing.txt";
const CONFIG_NAME = "nexgen-save-reminder.config.json";

// What the engine wrote for the hooks to say, in its language; nothing for a script deployed alone.
function sidecar() {
  try {
    const path = join(dirname(fileURLToPath(import.meta.url)), CONFIG_NAME);
    return JSON.parse(readFileSync(path, "utf8")) || {};
  } catch {
    return {};
  }
}

// Where the text can be, nearest first. A deployer that copies only this script (the old
// vault agent-sync did) must not silence the briefing: the installed engine ships the text too.
function briefingPaths() {
  const paths = [join(dirname(fileURLToPath(import.meta.url)), BRIEFING_NAME)];
  if (process.env.AGENT_ENGINE_ROOT) {
    paths.push(join(process.env.AGENT_ENGINE_ROOT, "agent-universal-layer", "hooks", BRIEFING_NAME));
  }
  paths.push(join(homedir(), ".nexgen-engine", "03-INFRA", "agent-universal-layer", "hooks", BRIEFING_NAME));
  return paths;
}

// A missing or unreadable briefing everywhere is no briefing: the session goes on, unchanged.
function briefingText() {
  for (const path of briefingPaths()) {
    try {
      const text = readFileSync(path, "utf8").trim();
      if (text) return text;
    } catch {
      // try the next place
    }
  }
  return "";
}

await import("./nexgen-worker.mjs").then((worker) => worker.workerHook(sidecar(), false), () => {});

process.stdin.on("error", () => process.exit(0));
process.stdout.on("error", () => process.exit(0));

const cli = process.argv[2] || "claude";

const chunks = [];
process.stdin.on("data", (c) => chunks.push(c));
process.stdin.on("end", () => {
  let event = {};
  try {
    event = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
  } catch {
    process.exit(0);
  }

  const name = event.hook_event_name || event.hookEventName || "";
  const source = event.source || event.trigger || "";
  let context = "";
  const texts = sidecar().texts || {};

  if (name === "SessionStart" && sidecar().enabled !== false) {
    const parts = [];
    // Brief only when context was actually lost (resume/after-compact) on Claude;
    // Antigravity invokes SessionStart on new sessions only, with no source/resume field.
    if (cli === "antigravity" || source === "resume" || source === "compact") {
      const briefing = texts.briefing || briefingText();
      if (briefing) parts.push(briefing);
    }
    const cwd = String(event.cwd || process.cwd());
    if (cli === "claude" && source === "compact" && texts.resumed
        && !isBotHome(cwd)) parts.push(texts.resumed);
    context = parts.join("\n\n");
  }

  if (context) {
    try {
      const output = cli === "antigravity"
        ? { injectSteps: [{ systemMessage: { systemMessage: context } }] }
        : { hookSpecificOutput: { hookEventName: name, additionalContext: context } };
      process.stdout.write(JSON.stringify(output) + "\n");
    } catch {
      // ignore
    }
  }
});
