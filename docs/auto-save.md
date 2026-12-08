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

A rule can be forgotten in a long session, so the engine adds three small reminders. They only speak, never block,
and say nothing if anything goes wrong.

| Moment | What happens |
|---|---|
| The session starts | The assistant gets a short briefing from the Vault (Claude). |
| Before the conversation is shortened | A line reminds it to save what matters first. |
| The session ends | If it made at least 15 tool calls and wrote nothing to the Vault, one line asks it to save. |

| Assistant | Start | Before shortening | End | Tried with the real program |
|---|---|---|---|---|
| Claude Code | yes | yes | yes | all three |
| Codex | no | the message reaches the screen, not the model | yes (accept the new hooks once in `/hooks`) | the end |
| OpenCode | no hook exists | yes | no hook exists | before shortening |
| Antigravity | no | no | yes | not tried: the hook is written from its documentation and has not been seen working |

"Tried" means a real session showed it. Where the table says the message reaches the screen, you see the reminder but the
assistant does not, so it saves nothing because of it. Where no hook exists, the rule in the instructions is the only
protection.

## Is it working?

The engine does **not** keep a count of Vault writes per session today, so there is no number to read. What exists are
two indirect signals:

- **Saves happen.** Every note written through the Vault tools is one Git commit in the Vault, so
  `git -C <your Vault> log --since="7 days ago" --oneline` is the real list of what was saved, with dates. A week of
  working sessions with no commits means the rule is not being followed.
- **Sessions that should have saved and did not.** Each time the end-of-session reminder fires, it leaves an empty file
  in a `save-reminder` folder in the engine's state directory. The number of files is a lower bound of the sessions with
  15 or more tool calls and no write (it counts only assistants that have the end hook, and only once per session).

If both stay quiet, `nexgen doctor` still tells you whether the reminders are installed. A real per-session count would be
a new feature; it is not promised here.

## Check it, turn it off

`nexgen doctor` has a line for it: on or off, and which reminders each assistant has. To turn every reminder off, put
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
