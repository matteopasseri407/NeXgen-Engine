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

A rule can be forgotten in a long session, so the engine adds a few small reminders. The model still decides what is
worth saving: no hook calls a model, and a hook that fails says nothing.

| Moment | What happens |
|---|---|
| The session starts | The assistant gets a short briefing from the Vault (Claude Code, Antigravity, DeepSeek Harness). |
| The conversation is shortened | Claude Code is told to list in the summary what is not saved, and is asked to save right after it. OpenCode asks the summary for the same list. Codex shows a line on screen before it. |
| The first turn that ends after a summary | Claude Code and Codex: if nothing was written to the Vault since the summary, the turn is held once and the assistant is asked to save, or to say in one line that there is nothing to save. Never while a hook is already holding the turn. |
| A turn ends | After at least 40 tool calls since the last successful Vault write (or since the start), it is asked to save; again every 40 further calls, 4 times at most. Each successful write starts the count and the 4 again. |
| An Orca bot chat | No save reminder is given at turn end or after a summary. Bot chats are recognized by `bot.json` and `SOUL.md` in the working folder. Every other Orca chat, a person's included, gets the reminders at the same threshold as any other session: Orca sets its environment variables in every chat, so they do not tell a worker apart. |

Each reminder is one short sentence starting with `NeXgen:`, in the language of the engine (English or Italian); what
counts as a lasting fact stays in the rules and in the `vault-save` skill. The sentences are written in the reminders'
settings file by `nexgen sync`. At the start of a session Claude Code adds them to the assistant's context without
showing them in the chat. Before a summary and at the end of a turn Claude Code has no hidden channel, so you can read
the sentence there, and for a summary it also prints its own line naming the hook command, which the engine cannot turn off.

| Assistant | Start | Before shortening | End | Tried with the real program |
|---|---|---|---|---|
| Claude Code | yes, on a resumed session and after a summary | yes (instructions for the summary) | yes | the start of a resumed session and the end; no real bot session was tried |
| Codex | no | the message reaches the screen, not the model | yes (accept the new hooks once in `/hooks`) | the end |
| OpenCode | no hook exists | yes (only the summary request reads it) | yes (the reminder is a session instruction, read at the next step) | the compaction hook fires; the end of a turn and the summary list have not been tried with a real model |
| Antigravity | yes, on a new session and on one resumed with `--conversation` | no hook exists | yes | the start and the end |
| DeepSeek Harness | yes, on a resumed session | no hook exists | yes | the end |
| OpenClaw | no | no | no | nothing to try |

What counts the work and what covers it:

| Assistant | End of turn | One request after a summary | In the unsaved list | Counted from |
|---|---|---|---|---|
| Claude Code | `Stop` hook | yes | yes | the session's log |
| Codex | `Stop` hook | yes | yes | the session's log |
| OpenCode | `session.idle` and `session.execution.*` events | no | yes | the plugin's tool hook |
| Antigravity | `Stop` hook | no: it documents no event for a summary | yes | the session's log |
| DeepSeek Harness | `Stop` hook, in profiles with the bridge | no | only where the sandbox lets the hook write | the session's log |
| OpenClaw | none | no | no | not counted |

A long chat does not make the end of a turn slower: the hook saves where it stopped reading the log and reads only what
was added. DeepSeek Harness is the exception, its hook cannot save that position and reads its log whole.

DeepSeek Harness has these reminders only in the profiles that carry its optional hook bridge: see
[clis.md](clis.md). `nexgen doctor` says in one line which assistants of that computer have no reminder at the end of a
session, and warns, by name, about the Orca bots whose agent has none (read from `orca bot list`; without Orca it says
nothing).

"Tried" means a real session showed it. Where the table says the message reaches the screen, you see the reminder but the
assistant does not, so it saves nothing because of it. Where no hook exists, the rule in the instructions is the only
protection.

## Is it working?

The engine keeps no count of Vault writes per session. What you can read:

- **Saves happen.** Every note written through the Vault tools is one Git commit in the Vault, so
  `git -C <your Vault> log --since="7 days ago" --oneline` is the real list of what was saved, with dates. A week of
  working sessions with no commits means the rule is not being followed.
- **Sessions that should have saved and did not.** `nexgen vault unsaved` lists them (`--json` for a bot). Each one is
  a session past the threshold since its last successful Vault write: date, assistant, session, working folder, number
  of tool calls since that write and where its log is, never its content. A successful write closes the entry, and it
  opens again if the session passes the threshold once more. When a bot has read the log and written to the Vault what
  was missing, `nexgen vault unsaved --done <id>` closes it. `nexgen doctor` says how many are waiting and warns when the
  oldest is more than 7 days old. How many times each session was reminded is in the `save-reminder` folder of the
  engine's state directory.

No model is called to build that list, and nothing distils a session by itself: a bot or a person does.

**Not covered by the list.** It is written at the end of a turn, so it does not see: DeepSeek Harness without its hook
bridge, and with it only where the hook's sandbox lets it write to the state directory; Codex until you accept the
hooks in `/hooks`; OpenClaw; a session closed or crashed before its first turn ended; the subagents of OpenCode.

## Check it, turn it off

`nexgen doctor` has a line for it: on or off, and which reminders each assistant has. It also runs each script once, on an event that changes nothing, and reports one that is missing or broken. To turn every reminder off, put
`save_reminders: false` in your Vault, in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`; the next `nexgen sync` takes
back only what the engine added. `save_reminder_tool_calls` in the same file changes the 40.

## What an Orca worker leaves behind

The cleanup of what an Orca worker creates travels on the same hooks and has its own switch, on by default:
`worker_cleanup: false` in the same file. Turning the reminders off does not turn it off. A worker's temporary folder is
`nexgen/<handle>` under the system's temporary folder, or `nexgen-<uid>/<handle>` where that folder is shared between
users. On Linux the program that waits for the delivery runs as a short `systemd --user` service (it is given only a few
folder and program variables), so closing the worker's terminal does not end it. While Orca still holds a worker's
terminal, its programs and folder stay. The wait starts when the worker's turn ends; in OpenCode also from the command
that sends `worker_done`. In the other assistants, if the coordinator releases the terminal before the turn has ended,
nothing starts it and the folder stays until the next worker's start removes it. In OpenCode the folder is made at the agent's first shell command, which gets it as `TMPDIR`;
a file written to `/tmp` by naming that path is not removed.

## An existing installation

An installation made before this rule does not receive it on its own: the doctor reads the copy of the rules in your
Vault. It warns with `bootstrap.rules_newer`, naming the rules missing, giving the lines to add, and printing the one command that saves your file as `AGENTS.before-core.md`, takes the
engine's `instructions/AGENTS.md` and its rule list, and leaves you to put your own lines back. Your own file is never
overwritten by the engine.

## Skills that help

`vault-save` saves one fact on request and checks what it contradicts. `vault-close` closes a session by writing what
lasts. `vault-groom` tidies old or duplicated notes: it shows a preview first and changes nothing until you confirm.
