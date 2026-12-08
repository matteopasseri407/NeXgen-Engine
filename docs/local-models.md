# Local models, one at a time

🇮🇹 [Italiano](it/local-models.md)

A PC with a 12 GB graphics card holds ONE local model at a time. Local models are for sensitive data that
must not leave the company and for light work that should not spend a plan. Orca does not know this: a local
bot is an OpenCode agent on a local model, a stopped server fails the turn with a connection error, and two
bots on two models would both load. `nexgen local` is the small piece that prevents that.

## The file

One per machine, outside the repository and the shared Vault: `~/.config/nexgen/local-models.yaml`
(`NEXGEN_LOCAL_MODELS` points elsewhere). Copy `03-INFRA/agent-universal-layer/templates/local-models.yaml.example`.
Each model has `name`, `start` (a list: program and arguments), `stop` (a list, optional: without it nexgen ends
the process it started), `health` (a local address that answers when the model is ready), `opencode_model`
and an optional `note`. A command given as one string is refused: nothing goes through a shell.

## The commands

All take `--json` and print one valid JSON object, errors included. None asks a question or waits in a queue.

- `nexgen local status`: read-only. Which declared model answers, which is in use and until when. `safe` is false,
  with the models named in `running_together` or `outside_the_lock` and the remedy in `problems`, when two answer
  together or one answers that `nexgen local use` does not hold (started by hand, or its use expired). A local bot
  reads this before every job.
- `nexgen local use <name> [--minutes N] [--force]`: under one lock per machine. If `<name>` already answers it
  renews the use and returns. Otherwise it stops the model that answers, starts `<name>` detached from the terminal,
  waits for `health` and says so. If it does not come up, it stops what it started and shows the last log lines.
- `nexgen local stop`: stops the model that answers and frees the use.

"In use" means `use` marks the model as busy for N minutes (default 15), renewed by every `use` of the same
model. A `use` of ANOTHER model while the first is busy and answering is refused with exit code 3 and one line
("in use by ... until ..."), unless `--force`. A model that died, or an expired use, holds nothing.
Exit codes: 0 done, 1 failed, 2 wrong declaration or arguments, 3 refused (busy, or another `use` is running).

## What is guaranteed

One model at a time is guaranteed only for whoever goes through `nexgen local use`. The lock does not stop a model
started by hand or by another program, and a model left running after its use expired is not stopped either. Those
are only reported: by `nexgen local status` and by `nexgen doctor`.

## The rule for a bot on a local model

First step of every turn: `nexgen local use <name> --json`. If it is refused, tell the person and do not insist.

The doctor checks the file only when it exists: valid, start programs found, no two models answering, and none answering outside the lock.
Logs of each model: `~/.local/state/nexgen/local-lane/models/<name>.log`.
