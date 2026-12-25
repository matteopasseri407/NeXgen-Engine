# Team and company

🇮🇹 [Italiano](it/team.md)

The team is the base set of bots NeXgen proposes, so you can run each computer from a chat. Nothing is created
without you: the engine proposes a card for each bot, and the bot exists when you press **Create** in Orca.

## The roles

| Pack | Role | What it does |
|---|---|---|
| core | Coordinator | The head, always on the server: keeps priorities and final technical decisions, supervises development, and cares for the Linux side and from-scratch trials. |
| core | Developer | Second in command on the development computer: directs workers there, tries that system, and signs and publishes releases, never without a yes. |
| core | Machine | One per computer: governs NeXgen on that computer from the phone. |
| automations | Automations | Builds and maintains flows and scheduled automations. |
| mail | Mail | Reads only what the rules did not settle; never replies or deletes without a yes. |
| council | Council | Three throwaway workers, one per vendor, read-only, only on request, with the cost stated first. |
| local | Local | Sensitive data and light jobs on the model of this computer. |

## A product that ships its own team

An installed product can declare its own team folder, and NeXgen proposes those roles with the same flow (`nexgen team plan/offer/adopt`). The real instructions live in the product's skills (already synced by NeXgen); the role's `soul` stays short and points to those skills.

Declare the folder in the per-machine state file, `03-INFRA/agent-universal-layer/modules.state.yaml` (the same file where active modules live), under this host:

```yaml
hosts:
  this-machine:
    team_packs:
      - ~/path/to/product/team
```

Each path is a folder with the same schema as `03-INFRA/agent-universal-layer/team/`:

```text
team/
  team.yaml
  roles/
    <id>.yaml
```

`team.yaml` lists the role ids. Each role file uses the normal role schema. Rules for an external role:
- `pack` is the product's own name (for example `gestionale`), never `core`.
- `id` starts with the pack prefix `<pack>-` (for example `gestionale-coordinator`) and must not collide with a NeXgen role or another external role.
- `soul` is short and points to the product's skills.
- `common.yaml` is optional in the external folder.

A missing folder is a warning, not a crash. A colliding id is a readable error. `nexgen team plan` reports missing skills or MCP servers on an existing bot; it does not rewrite a bot's instructions.

The `nexgen council` command no longer exists. The `council` pack proposes three throwaway workers, one per vendor, read-only, only on request and with the cost stated first, not a group chat.

The roles are files in `03-INFRA/agent-universal-layer/team/roles/`. Every role works the same way: it changes nothing
outside the chat until you say so, saves durable facts to the Vault without being asked, and never puts a secret in chat.

Three rules apply to every role:

- **One owner per job.** A job has one bot that carries it and answers for it; the others ask that bot.
- **Reading others' content means no administrator powers.** Bots exposed to mail, reports or pages from others run under a system user with no administration. The head has its own, separate user.
- **A less trusted server never connects to a more trusted one.** Connecting one Orca to another allows opening terminals on it, so the connection goes only from the more trusted to the less trusted.

## Setting up a company, in order

1. **The computer.** Install it as in [first-start.md](first-start.md). Check: `nexgen doctor` shows no failure.
2. **Its role.** The always-on computer is the server: `nexgen role set server`. Any other is `nexgen role set workstation`.
   A server only reads the Vault and publishes through the Vault MCP; a workstation commits and publishes its own notes.
3. **Orca.** Install it, open it once, pair your phone. Check: `nexgen orca plan` shows the `orca` step as done.
4. **The team.** `nexgen team plan` shows what would be proposed (add `--pack mail`, `--pack automations` or `--pack council`
   for the optional ones). Ask any bot to run `nexgen team offer --run`, then press **Create** on each card. A second run
   proposes nothing that already exists.

   **Bots you already have.** If one of your bots already does a role, do not accept a second card: run
   `nexgen team adopt --bot <name or id> --role <role>`. It records on this computer that the bot covers the role, and
   `nexgen team plan` and `nexgen orca plan` count it as present. The bot itself is not touched, and Orca is only asked
   `orca bot list --json`. Add `--dry-run` to look first, `--list` to see what is adopted, `--remove --role <role>` to
   undo it, `--json` for a bot. Repeat it on each computer: the record is not synced.
5. **The Machine bot.** Ask it for the status: one line, then at most five lines of numbers. Ask it to prepare Orca and it
   walks `nexgen orca plan`, asking before each step.

### When the work is done

Finished workspaces are removed by Orca itself (Settings → Workspace Cleanup, every hour). `nexgen orca plan` shows each
rule that is off and, after your yes, turns it on: bot workspaces, merged, unchanged, orchestration workers, automation
runs; `inactive` is left to you. `nexgen doctor` says which are off. `orca workspace cleanup preview` says what would go
and why the rest stays. To keep one, pin it in Orca. For a bot's workspace Orca does not let ignored files hold it back:
they go with the folder, while its branch stays. Keep at most 4 workers at once on one computer.

Ask the Machine bot for the end-of-work cleanup. `nexgen orca clean` lists, and `--apply` closes, what a finished session
leaves running, which Orca does not look for, on Windows, Linux and macOS:

- **Programs left running**: demos, test servers, browsers with no window. One is closed only when all of this holds: it
  was born in an Orca workspace (program, working directory or script inside it), or it is a headless test browser with
  a profile in the temporary folder; who started it is over; it has run for an hour; it used next to no processor time
  over five seconds; no TCP connection is open; no worker or agent is in its workspace; and nothing in its tree is an
  agent CLI, Orca, a bot, an MCP server, a model server, a browser with a window or on the keep list. Whatever cannot be
  read keeps it, and the line says why. macOS is read through `ps`, `lsof` and `launchctl` and has not been tried live.

- **Orphaned helpers**: MCP bridges and servers, and headless browsers something was driving, from a closed list of
  command lines, running for more than 10 minutes with no agent CLI, Orca or other living program above them. On Linux
  the user's systemd, `orca-provider-exec` and `orca-agents` only adopt them, so they do not count as a session.
  `--apply` asks them to end and forces what is still there a few seconds later. Never listed: Orca, a browser with a
  window, local model servers, systemd services.
- **Terminals** with no output for more than 24 hours: only reported. `--apply --terminals` closes them.
- **Projects** whose folder is gone: reported with Orca's own `orca project setup-delete` command, which you run.

Without Orca only the helpers and temporary test browsers are listed or closed. What must be left alone goes in `~/.config/nexgen/clean-keep.txt`, one entry
per line: a folder, or a piece of a command line. `--check` prints one line and exits 0 when `--apply` would close
something, 1 when it would not; with `--terminals` idle terminals count too. `--json` works everywhere.

To run the cleanup with no model, use `--apply --unattended` as an automation's precheck: it prints nothing and exits 1
when all is well, so no run starts; when something would not close it prints it and exits 0.

`nexgen orca plan` proposes a **daily end-of-work cleanup** for the Machine bot: Orca runs
`nexgen orca clean --apply --unattended` as its check, which does the cleanup itself, so a model starts only when
something would not close; on Claude and Codex it names their cheapest model (other agents keep the bot's own). An
automation you already have with the old `--check` keeps working.

### The basic rounds and the reserve model

`nexgen orca plan` proposes two rounds for the Machine bot, each behind a check with no model: the weekly health check
(`nexgen doctor --check`: exit 0 when something is broken or warns) and the daily cleanup above.

Which model each tier runs on is written once, in `team-models.yaml` beside the MCP manifest: copy
`03-INFRA/agent-universal-layer/mcp/team-models.yaml.example`. Without the file the bots keep their own models, and the
two rounds take the cheapest one of Claude and Codex once the bot exists.

A tier may name a `reserve` on another agent. A recurring round that allows it is then proposed twice, with the same
schedule and the same request: the main one runs only while its agent has quota, the twin on the reserve model only
when it does not. The quota is asked first, so only one of the two runs the round's own check. A check the round already had still applies to both. A round marked as sensitive data (the mail
digest) never has a twin and never changes model: when its plan is out, that run is skipped.

The check is `nexgen orca quota <agent>`. It reads only `orca account list --json` (session, week and month, where
Orca has them) and exits 0 while every known window is under 95% (`--below` moves it), 1 otherwise; `--missing` is the
opposite and `--json` gives the numbers. When Orca cannot say, the main round starts, the twin does not, and a line on
stderr says so. A name is matched ignoring case, hyphens and underscores (`opencode-go` and
`opencodeGo` are one plan); a name Orca does not list exits 2 and prints the valid ones. `nexgen orca plan` adds neither the check
nor the twin for an agent that has no plan in that list, and says so on the step. A round created before the file existed has no quota check: `nexgen orca plan` shows which one to add.

`nexgen orca quota` shows how fast each plan is going and remembers the person's answer. With no name it prints,
per plan: state (`to ask`, `divided` or `free`), used, renewal day, days to renewal, and whether at the average pace
since a window started it runs out before renewal (`too early to tell` in the first half day). Every window longer
than a day is checked: the first one to empty is named with its days. When the state is `to ask` and a plan runs
out, the line is followed by the question to put to the person and the two commands, and JSON carries the same text
in `question`. A plan Orca lists with no reading is left out of the text and stays `known: false` in JSON.

Record the answer with `nexgen orca quota <agent> --pace daily [--keep 26] [--days-off 2026-12-28]` or
`--pace free`. It is one answer per plan, shared by every agent on the computer, and it lasts until the window that
was tightest when it was given renews (a date that moves by less than an hour is the same renewal); the other plans keep theirs. `daily` splits the quota across the local
calendar days left: today's share is `start + (100 - keep - start) / days`, where `start` is the first reading of the
day and `keep` is what stays yours. `--days-off` leaves out future dates. The session window is not split, the cap
never goes above `--below`, and with today's share used the check exits 1 (0 with `--missing`), so the reserve can
start. With `to ask` or `free` the check's text and exit code are the usual ones. The answers live in
`orca-quota.json` in the engine state directory; if it is damaged the check says so and starts again.

For an agent: before a worker or a long job, read the picture. When it prints a question, ask the person once and
record the answer; record it without asking if the person already said it. Automations and workers with nobody in the
chat never ask. Name the worker's model, leave a lane at its limit alone, run one heavy
worker at a time and at most 4 light ones per computer. A worker already started cannot be stopped.

The reserve covers automations only. A bot's own chat cannot be moved to another model from outside: that needs Orca.

For each further computer, repeat steps 1 to 3 and 5. The Coordinator lives on the server, so a workstation is offered
the Developer and a Machine bot named after that computer.

## Who may read what

Notes that only some computers may read go in **memory spaces**: one note server per space, with its own repository and
one token per computer. See [spaces.md](spaces.md). A lighter tool keeps some folders of a single Vault to some
computers:

By default the Vault has one key and everybody who has it reads and writes everything. To give each computer its own key,
record who wrote each note, and keep some folders to some computers, set up access rules on the Vault server: see
[vault-company-access.md](vault-company-access.md). It controls the Vault's MCP door only. Whoever can read the Vault's
repository or the server reads everything in it.

## The limits today

- There is no guided company installation yet: `nexgen init` does not ask who the memory is for. Spaces are set up by
  hand, following [spaces.md](spaces.md), and a person at a keyboard creates and stores each token.
- The folders a team role names are only text in the bot's card and block nothing. What restricts reading is the token
  of a space, or the access rules of a room.
- Without spaces, the model is one profile and one Vault per person or per small team that fully trusts itself: no per-person secrets,
  no per-person audit. Several people on one shared server back end means full mutual trust. See [SECURITY.md](../SECURITY.md).
- The licence is PolyForm Noncommercial 1.0.0: noncommercial use is free. Use inside a company or for paid work needs a written agreement with the author; see [COMMERCIAL.md](../COMMERCIAL.md) for how to ask.
- The older "Team members" list in `99-INDEX/USER-PROFILE.md` (who owns which skills, with `AGENT_TEAM_MEMBER`) still
  works and is described in [lazy-skills.md](lazy-skills.md). It routes skills; it is not a security boundary.
