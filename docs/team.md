# The team of bots

🇮🇹 [Italiano](it/team.md)

NeXgen puts the same skills, MCP servers, instructions, secrets and memory (the Vault) on every CLI and every machine.
Orca stands in front: bots, chat, workers, and an app for your phone. The team is the base set of bots NeXgen proposes, so you can run a machine from a chat.

Nothing here is created without you. The engine proposes a card for each bot, and the bot exists when you press **Create**.

## Roles

One YAML file per role in `03-INFRA/agent-universal-layer/team/roles/`, listed in `team.yaml`.
A role has an `id`, a neutral `name`, a one-sentence `purpose`, where it `lives` (`server`, `every-machine`, `any`), a `tier` (`frontier`, `standard`, `light`, `local`: a band, never a vendor or a model), its `soul` (the rules of the bot), the `skills` and `mcp` servers it expects, the Vault `spaces` it reads and writes, and optional `automations`.

Every soul says the same three things: change nothing outside the chat until the person says so, save durable facts to the Vault without being asked, and never put a secret in chat.

| Pack | Role | What it does |
|---|---|---|
| core | Coordinator | The front door, on the server: routes requests and reports back. |
| core | Developer | Code: directs workers, never publishes without a yes. |
| core | Machine | One per computer: governs NeXgen on that machine from the phone. |
| automations | Automations | Builds and maintains flows and scheduled automations. |
| mail | Mail | Reads only what the rules did not settle; never replies or deletes without a yes. |
| council | Council | Three advisers from different vendors, only on request, cost stated first. |
| local | Local | Sensitive data and light jobs on the model of this computer, one local model at a time. |

## Three commands

```bash
nexgen team plan [--pack <name>]... [--json]     # read-only: per role, where it goes, whether Orca has it, what is missing here
nexgen team offer [--pack <name>]... [--role <id>]... [--run] [--json]
nexgen orca plan [--json]                        # read-only: the steps that prepare Orca, each with its state and who runs it
```

`team plan` validates the role files, then says per role where it belongs (from `nexgen role` and `lives`), whether Orca already has a bot for it, and which skills, MCP servers and Vault spaces this machine lacks.
A bot is recognised by a marker at the start of its purpose, `[nexgen-role:<id>]` (`@<computer>` for the Machine role).
`team offer` prints the exact `orca bot create --offer ...` command for each role Orca does not have; `--run` hands them to Orca.
Orca accepts an offer only from a bot's chat, so outside one the engine says so in a line.
A second run proposes nothing that exists. Without Orca installed, each command says so and stops without an error.
On a machine that declares local models (`~/.config/nexgen/local-models.yaml`), `orca plan` adds a `local-models` step, `done` when the declaration is usable.

## From the phone, in five steps

1. On the machine: install the engine and Orca, then `nexgen role set server` if it is the always-on one.
2. In any bot's chat, ask: "prepare Orca". The bot reads `nexgen orca plan --json` and goes step by step, asking before each.
3. It runs `nexgen team offer --run`. You press **Create** on each card on the phone.
4. Ask the Machine bot for the status. It answers in a line, then at most five lines of numbers.
5. Ask for a change ("turn off that MCP server for Codex"). It shows what would change, waits for your yes, runs it and checks with the doctor.

## What the team does not do today

The security and identity model is still mono-user: one profile and one Vault token for all, no per-person secrets, no per-person audit.
Read [org-deployment.md](org-deployment.md) and [SECURITY.md](../SECURITY.md) before sharing one Vault between people.
The licence is PolyForm Noncommercial 1.0.0 and no commercial licence is offered ([COMMERCIAL.md](../COMMERCIAL.md)): evaluating internally is fine, running it as part of paid work is not covered.
