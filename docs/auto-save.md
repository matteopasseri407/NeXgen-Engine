# Saving by itself

🇮🇹 [Italiano](it/auto-save.md)

You should not have to say "remember this". When you decide something, change direction, or a long piece of work
produces a fact worth keeping, the bot writes it into the Vault in the same turn and tells you in one line what it saved.
The Vault is plain Markdown in Git, so you can read it and undo any change.

## The rule

Two lines in the instructions every assistant reads:

- **Save without being asked.** A decision, a new direction, a worker's report: write it to its note at once.
- **Fix what it contradicts.** Look for the notes the new fact makes wrong, then correct them or mark them as replaced.
  Notes are archived, never deleted.

## The reminders

A rule can be forgotten in a long session, so the engine adds a few small reminders. They only speak, never block,
and say nothing if anything goes wrong.

| Moment | What happens |
|---|---|
| The session starts | The assistant gets a short briefing from the Vault (Claude Code, Antigravity, DeepSeek Harness). |
| The conversation is shortened | Claude Code is asked to save right after it. OpenCode asks the summary to list what is not saved yet. Codex shows a line on screen before it. |
| A turn ends | After at least 15 tool calls and no successful Vault write, two lines ask it to save; again every 30 further calls, 4 times at most in a session. |

| Assistant | Start | Before shortening | End | Tried with the real program |
|---|---|---|---|---|
| Claude Code | yes, on a resumed session and after a summary | no (it is asked right after the summary instead) | yes | the start of a resumed session and the end; the request after a summary has not been seen yet |
| Codex | no | the message reaches the screen, not the model | yes (accept the new hooks once in `/hooks`) | the end |
| OpenCode | no hook exists | yes (only the summary request reads it) | no hook exists | the hook fires; the list in the summary has not been tried with a real model |
| Antigravity | yes, on a new session and on one resumed with `--conversation` | no hook exists | yes | the start and the end |
| DeepSeek Harness | yes, on a resumed session | no hook exists | yes | the end |
| OpenClaw | no | no | no | nothing to try |

DeepSeek Harness has these reminders only in the profiles that carry its optional hook bridge: see
[clis.md](clis.md). `nexgen doctor` says in one line which assistants of that computer have no reminder at the end of a
session.

"Tried" means a real session showed it. Where the table says the message reaches the screen, you see the reminder but the
assistant does not, so it saves nothing because of it. Where no hook exists, the rule in the instructions is the only
protection.

## Is it working?

The engine keeps no count of Vault writes per session. What you can read:

- **Saves happen.** Every note written through the Vault tools is one Git commit in the Vault, so
  `git -C <your Vault> log --since="7 days ago" --oneline` is the real list of what was saved, with dates. A week of
  working sessions with no commits means the rule is not being followed.
- **Sessions that should have saved and did not.** `nexgen vault unsaved` lists them (`--json` for a bot). Each one is
  a session past the threshold with no successful Vault write: date, assistant, session, working folder, number of tool
  calls and where its log is, never its content. A write later in the same session removes it. When a bot has read the
  log and written to the Vault what was missing, `nexgen vault unsaved --done <id>` closes it. `nexgen doctor` says how
  many are waiting and warns when the oldest is more than 7 days old. How many times each session was reminded is in the
  `save-reminder` folder of the engine's state directory.

No model is called to build that list, and nothing distils a session by itself: a bot or a person does.

**Not covered by the list.** It is written by the end-of-turn hook, so it does not see: OpenCode (it has no such hook);
DeepSeek Harness without its hook bridge, and with it only where the hook's sandbox lets it write to the state
directory; Codex until you accept the hooks in `/hooks`; OpenClaw; a session closed or crashed before its first turn
ended. A session that saved once and then went on working is not listed either.

## Check it, turn it off

`nexgen doctor` has a line for it: on or off, and which reminders each assistant has. It also runs each script once, on an event that changes nothing, and reports one that is missing or broken. To turn every reminder off, put
`save_reminders: false` in your Vault, in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`; the next `nexgen sync` takes
back only what the engine added. `save_reminder_tool_calls` in the same file changes the 15.

## An existing installation

An installation made before this rule does not receive it on its own: the doctor reads the copy of the rules in your
Vault. It warns with `bootstrap.rules_newer`, naming the rules missing, giving the lines to add, and printing the one command that saves your file as `AGENTS.before-core.md`, takes the
engine's `instructions/AGENTS.md` and its rule list, and leaves you to put your own lines back. Your own file is never
overwritten by the engine.

## Skills that help

`vault-save` saves one fact on request and checks what it contradicts. `vault-close` closes a session by writing what
lasts. `vault-groom` tidies old or duplicated notes: it shows a preview first and changes nothing until you confirm.
