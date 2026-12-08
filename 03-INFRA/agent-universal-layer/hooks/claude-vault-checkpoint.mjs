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
// The briefing TEXT is not written here: it is the data file `vault-briefing.txt` beside
// this script. Deploy the .txt next to this file; without it the hook falls back to the
// copy the installed engine carries.
//
// The hook only injects context; the actual write still needs the model. It never blocks,
// never writes, never prints secrets. On any error it exits 0 silently (must not break
// sessions).
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const BRIEFING_NAME = "vault-briefing.txt";
const SAVE_AFTER_SUMMARY =
  "[KnowledgeVault] Your context was just summarized: save to the Vault now any durable fact from before the " +
  "summary that is not saved yet (a decision, a changed direction, a result that cost work), and fix the notes " +
  "it contradicts. If there is none, carry on.";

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

  if (name === "SessionStart") {
    const parts = [];
    // Brief only when context was actually lost (resume/after-compact) on Claude;
    // Antigravity invokes SessionStart on new sessions only, with no source/resume field.
    if (cli === "antigravity" || source === "resume" || source === "compact") {
      const briefing = briefingText();
      if (briefing) parts.push(briefing);
    }
    if (cli === "claude" && source === "compact") parts.push(SAVE_AFTER_SUMMARY);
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
