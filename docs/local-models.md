# Local models

🇮🇹 [Italiano](it/local-models.md)

Local models are for sensitive data that must not leave the company and for light work that should not spend a
plan. A graphics card holds a limited number of them, usually one, and Orca does not know it. `nexgen local`
declares the models of one computer, starts and stops them, and puts them in the CLIs as local providers.

## Declare a model

One file per computer, outside the repository and the Vault: `~/.config/nexgen/local-models.yaml`
(`NEXGEN_LOCAL_MODELS` points elsewhere). The commented example is
`03-INFRA/agent-universal-layer/templates/local-models.yaml.example`. Three kinds of entry:

- llama.cpp: `nexgen local add small --model ~/models/small.gguf --ctx 32768 --vram-gb 6 --preset qwen4`
- Strata: `nexgen local add big --engine strata --profile app-1 --port 18500`
  (`strata profile list` names the profiles; the profile decides the port)
- your own commands: write `start`, `stop`, `health` and `opencode_model` in the file by hand.

`--program` gives the full path of `llama-server` or `strata` when it is not on PATH. `--preset` copies sampling
values into your file, where you change them; each comes from a page of the Unsloth docs, listed in
`03-INFRA/scripts/nexgen_local/presets.py`. A client may override them per request. If a Strata server asks for a
key, give only the NAME of the variable: `--api-key-env`. `nexgen local list` and `remove <name>` complete the set.

## Start and stop

All commands take `--json` (on failure: `ok: false`, `error`, `remedy`, non-zero exit); those that write take
`--dry-run`. None asks a question or waits in a queue.

- `nexgen local use <name> [--minutes N] [--force]`: stops what does not fit beside it, starts it without any
  window, waits for its health check and marks it in use (default 15 minutes). It says why when it cannot:
  program missing, model file missing, port taken, not enough memory, no answer in time (with the last log lines).
- `nexgen local stop`: stops what answers and frees the use. `nexgen local status`: read-only; `safe` is false
  when a model runs outside the lock or those running do not fit the card (`problems` says what to do).

## Little video memory

Models run one at a time, unless every one of them declares `vram_gb` and the sum fits `gpu_vram_gb` (or, when
you do not declare it, what `nvidia-smi` reports). The desktop uses memory too: declare what is really free.
Asking for another model while one is in use is refused (exit code 3, who holds it and until when). A model
bigger than the card is not started. With too little memory lower `ctx` or `gpu_layers`.

## In the CLIs

After `nexgen sync`, each llama.cpp or Strata model is a provider `nexgen-local-<name>` on 127.0.0.1. It is never
set as the default. `nexgen plan` says which CLIs get it: OpenCode and Codex yes (Codex needs a context of at least
25000 tokens: `codex -c model_provider=nexgen-local-<name> -m <model>`); Claude, Antigravity, OpenClaw and dsh no.
Never run `strata connect ... --write`: it makes the local model a CLI's default. Your own-command entries keep the
provider you configured yourself.

## From the phone: one bot per model

`nexgen orca plan` proposes one bot per declared model, as a card you approve; pick the model on the card. The bot
checks `nexgen local status`, turns its model on with `nexgen local use <name>`, saves durable facts to the Vault
and never asks for secrets in chat. A bot whose chat runs ON a stopped model cannot answer: first ask the Machine
bot (it runs on a plan) to "turn on <name>", then talk to the model's bot.

The doctor checks the file when it exists: programs, model files, ports taken by others, memory.
Logs: `~/.local/state/nexgen/local-lane/models/<name>.log`.
