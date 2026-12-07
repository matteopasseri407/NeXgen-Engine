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

| Assistant | Reminders it gets |
|---|---|
| Claude Code | start, before shortening, end |
| Codex | before shortening, end (accept the new hooks once in `/hooks`) |
| Antigravity | end only |
| OpenCode | before shortening only |

## Check it, turn it off

`nexgen doctor` has a line for it: on or off, and which reminders each assistant has. To turn every reminder off, put
`save_reminders: false` in your Vault, in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`; the next `nexgen sync` takes
back only what the engine added. `save_reminder_tool_calls` in the same file changes the 15.

## An existing installation

An installation made before this rule does not receive it on its own: the doctor reads the copy of the rules in your
Vault. It warns with `bootstrap.rules_newer`, listing the lines missing, and the fix is to copy them from the engine's
`instructions/AGENTS.md`. Your own file is never overwritten.

## Skills that help

`vault-save` saves one fact on request and checks what it contradicts. `vault-close` closes a session by writing what
lasts. `vault-groom` tidies old or duplicated notes: it shows a preview first and changes nothing until you confirm.
