# Local models

🇮🇹 [Italiano](it/local-models.md)

Local models are for sensitive data that must not leave the company and for light work that should not spend a
plan. A graphics card holds a limited number of them, usually one, and Orca does not know it. `nexgen local`
declares the models of one computer, starts and stops them, and puts the llama.cpp ones in the CLIs as local
providers.

## Declare a model

One file per computer, outside the repository and the Vault: `~/.config/nexgen/local-models.yaml`
(`NEXGEN_LOCAL_MODELS` points elsewhere). The commented example is
`03-INFRA/agent-universal-layer/templates/local-models.yaml.example`. Four kinds of entry:

- llama.cpp: `nexgen local add small --model ~/models/small.gguf --ctx 32768 --vram-gb 6 --preset qwen4`
- Strata: `nexgen local add big --engine strata --profile app-1` (`strata profile list` names the profiles)
- Unsloth Studio: `nexgen local add open --engine unsloth --model <repo>:<QUANT>`, as Studio lists the model
- your own commands: write `start`, `stop`, `health` and `opencode_model` in the file by hand.

`--program` gives the full path of `llama-server`, `strata` or `unsloth` when it is not on PATH. `--preset` copies sampling
values into your file, where you change them; each comes from a page of the Unsloth docs, listed in
`03-INFRA/scripts/nexgen_local/presets.py`. A client may override them per request. If a Strata or Unsloth server
asks for a key, give only the NAME of the variable: `--api-key-env`. `nexgen local list` and `remove <name>`
complete the set.

## Strata and Unsloth keep their own settings

The settings you tuned inside those programs are the ones used; the declaration never restates them. The context
(and for Strata the port and model name) is read again from the program each time, and `list`, `plan` and the
doctor show it with the file and field it came from. A `ctx`, `port` or `model` in your file that says otherwise
is reported by the doctor. Settings that cannot be read mean the model is not started.

- Strata: the saved profile, started and stopped with `strata runtime start|stop`.
- Unsloth Studio: `unsloth studio --api-only` plus a load with the saved settings; `stop` unloads it. Create an
  API key in Studio and store it with `nexgen secret set UNSLOTH_API_KEY` (or the name in `api_key_env`):
  `nexgen local` reads it from its environment, else from this computer's deposit. `unsloth studio stop` is never
  used: it ends every Studio server, your open app included.

## Start and stop

All commands take `--json` (on failure: `ok: false`, `error`, `remedy`, non-zero exit); those that write take
`--dry-run`. None asks a question or waits in a queue.

- `nexgen local use <name> [--minutes N] [--force]`: stops what does not fit beside it, starts it without any
  window, waits for its health check and marks it in use (default 15 minutes). It says why when it cannot:
  program missing, model file missing, port taken, not enough memory, no answer in time (with the last log lines).
  While a start goes on it prints a line every 30 seconds with the time passed and what the program reports (not
  with `--json`, which gets `seconds` in the reply); `status` shows how long the last start took.
- `nexgen local stop`: stops what answers and frees the use. It ends a process only when it is still the one it
  started (same creation time and program); otherwise it closes nothing and says so. `nexgen local status`: read-only; `safe` is false
  when a model runs outside the lock or those running do not fit the card (`problems` says what to do).

## The gate: one address per model, started on demand

A `gate` block on an entry puts a small server of NeXgen in front of the model, on a port of its own
(`gate.port`); `nexgen sync` then points that model's providers at the gate, not at the model.

    - name: big
      engine: strata
      profile: app-1
      gate:
        port: 8090            # where clients talk; the model keeps its own port
        idle_minutes: 15      # optional: stop it after this long without a request
        tools:                # optional: the MCP servers the gate runs for it, read-only
          - name: vault
            command: [python, my_mcp_server.py]
            allow: [search_notes, read_note]

- The first request starts the model; if the other gated model answers, it is stopped first, the way
  `nexgen local use` already decides one model at a time.
- Before starting anything the gate asks the card. It refuses at once with HTTP 503 (`card_busy`,
  "The video card is busy: try again later", with `x-should-retry: false` so OpenCode shows it at once instead of
  retrying for a minute and a half) when `nvidia-smi` reports less free video memory than the
  model's `vram_gb` (8 GB when the entry does not say), or when a program in the file's top-level
  `game_processes` is running (default: `forzahorizon6`). A missing or failing `nvidia-smi`, or an
  unreadable process list, never blocks. Nothing is queued: the gate does not retry a refused request.
  The game check comes before anything else, so a refused switch stops no other model; what a game does to the
  model already up is described further down. When switching,
  the other gated model is stopped first and the gate waits up to ten seconds for its memory to free.
- When the model's own server refuses a conversation that does not fit its context window, the gate
  answers HTTP 400 with `code: context_length_exceeded` and the sentence "The conversation is too long for
  the local model: open a new chat", instead of passing the server's generic error. It sends the request
  once and does not retry.
- Every request restarts the idle clock. After `idle_minutes` without one the gate stops the model it
  started (never one it found running) and frees its use.
- For a gate that declares `tools`, the gate runs the tool loop itself: each server is a stdio MCP
  server started through `gate_filter.py`, the engine's copy of the Strata bridge filter. `allow`
  names the only tools the model may see and call; every other tool of that server is hidden and a
  call to one is refused before it reaches it. A server with no `allow` gives the model nothing.

One hidden process serves every gated model of this machine:

- `nexgen local gate run`: serve in this process (the logon entry runs it hidden).
- `nexgen local gate start` / `stop`: start it now, hidden, or stop it and the models it started.
- `nexgen local gate install` / `uninstall`: the Startup entry that starts it at logon, at low priority.
- `nexgen local gate status`: read-only; each model's gate port, whether it listens and whether the model answers.

Its log is `~/.local/state/nexgen/local-lane/models/gate.log`.

### Keep the conversation across an idle stop (off unless declared, Strata only)

A long chat takes the model a while to read again after it was stopped. With `resume_chat` the gate writes it to
disk before an idle stop and gives it back after the next start, before the first request:

```yaml
      gate:
        port: 8090
        resume_chat: true
```

Strata writes only where its run config says, so that file needs one more key, the folder of the gate (absolute,
your own home):

```json
"slot_save_path": "C:\\Users\\you\\.local\\state\\nexgen\\local-lane\\models\\chat"
```

The gate never edits it. Without the key, or with another folder, nothing changes and the gate says so in its log
when it starts.

- Saved only when the conversation is at least 20,000 tokens, and only at the idle stop. A game, a switch to the
  other model, `gate stop` and a model started by hand save nothing.
- The gate waits at most 30 seconds for a save and 10 for a restore. Whatever fails (slow or full disk, under 10 GB
  free, damaged file, another model or settings, a Strata without the command) is written to the log and the model
  reads the conversation as before; the chat shows no error. Strata cannot cancel a restore: after the 10 seconds the
  request is passed on and waits in Strata's queue until the restore ends.
- The file holds the conversation. There is one at most on the computer, in a folder of your home that is the
  gate's: anything else put there is deleted. It goes after being restored, after 12 hours, at `gate stop`, at
  `gate uninstall` and with the engine. With the gate not running, an old file is deleted at its next start.
- The write runs at Strata's own speed: it has no speed limit to set. A conversation of 90,000 tokens is under 1 GB.
- Only your last reply's turn is kept as a point to restart from: the client must send back the reasoning of past
  replies (OpenCode does), and a change earlier in the chat means reading it all again.

## Jobs for the local model: `nexgen local work`

`nexgen local work jobs.json --space <folder>` gives the local model's bot one job at a time: the instruction and
who uses its words go to the bot's main chat (no new chat is ever opened), the files it touched are compared with
the allowed ones, the job's commands judge them. Green is committed; red goes back to the model; out of attempts
or minutes, the folder is put back and the next job starts. Nothing is pushed.

```json
{"jobs": [{
  "name": "round-rates",
  "title": "Round the instalments to the cent",
  "instruction": "monthly_rate() returns more than two decimals. Round half up, and keep the total equal to the price.",
  "words": ["monthly_rate"],
  "paths": ["src/rates.py", "tests/test_rates.py"],
  "checks": [["python", "-m", "pytest", "-q", "tests/test_rates.py"]],
  "hidden": [{"from": "hidden/test_edges.py", "to": "tests/test_edges_hidden.py",
              "run": ["python", "-m", "pytest", "-q", "tests/test_edges_hidden.py"]}],
  "attempts": 3,
  "minutes": 30
}]}
```

- `paths`: what the model may change (`*` crosses folders, `src/` means all under it). `checks`: lists of
  arguments, never a shell line. `words`, `hidden`, `attempts` (3) and `minutes` (30) are optional.
- `hidden`: a check the model never sees. `from` is relative to the list, outside the folder; the file is copied
  to `to` only while `run` runs, and a red says to the model only that some case is missing.
- The list and the results file (`<list>.results.jsonl`, or `--results`) stay outside the folder. Each line holds
  the outcome (`done`, `failed`, `declined`, `stopped`), attempts, seconds and local tokens. A later run skips the
  first three; delete a line to try that job again.
- The folder is the root of a clean git folder on a branch that is not the main one, with its dependencies in place.
- It stops by itself before a message: a person at the computer, a game (`game_processes`), short memory, or
  `nexgen local work --stop`. The thresholds are the `work:` block of `local-models.yaml`. A turn already under way
  is left to finish. Presence is measured on Windows only, committed memory too: elsewhere it says so.
- Schedules, start conditions and alerts are Orca's (`orca automations`): to end a night run at a given hour, have
  an automation run `nexgen local work --stop`.
- Exit code: 0 all done, 1 some not done, 3 stopped with jobs left, 2 it could not start.

The bot is an Orca bot on OpenCode that reaches your local model, with file tools and **no terminal**. The command
refuses it unless its folder's `.opencode/opencode.json` denies `shell` and `task` outright. It does not write
that file: you do, with edit rights only on your work folders, for example:

```json
"permissions": [
  {"action": "*", "resource": "*", "effect": "deny"},
  {"action": "read", "resource": "*", "effect": "allow"},
  {"action": "grep", "resource": "*", "effect": "allow"},
  {"action": "glob", "resource": "*", "effect": "allow"},
  {"action": "external_directory", "resource": "/path/to/work/*", "effect": "allow"},
  {"action": "edit", "resource": "/path/to/work/*", "effect": "allow"},
  {"action": "shell", "resource": "*", "effect": "deny"},
  {"action": "task", "resource": "*", "effect": "deny"}
]
```

Limits: the checks run code the model has just written, with your rights and no sandbox, so give it only folders
and checks where that is acceptable. A change to a file git ignores is not seen. Tools of MCP servers you allow to
the bot are not inspected.

## What is guaranteed

What fits the card is guaranteed only for whoever goes through `nexgen local use`. The lock does not stop a model
started by hand or by another program, and a model left running after its use expired is not stopped either. Those
are only reported: by `nexgen local status` and by `nexgen doctor`. A llama.cpp or own-command server that `use`
itself started and is left running is no warning for the doctor: it says how long ago the use ended.

## The rule for a bot on a local model

First step of every turn: `nexgen local use <name> --json`. If it is refused, tell the person and do not insist.
A bot with the chat adapter has no shell of its own: its model is turned on first, by you or by the Machine bot.

## Little video memory

Models run one at a time, unless every one of them declares `vram_gb` and the sum fits `gpu_vram_gb` (or, when
you do not declare it, what `nvidia-smi` reports). The desktop uses memory too: declare what is really free.
Asking for another model while one is in use is refused (exit code 3, who holds it and until when). A model
bigger than the card is not started. With too little memory lower `ctx` or `gpu_layers`.
While a game is open the card is the game's. The top-level `game_processes` of the file (default `forzahorizon6`)
names the programs the gate watches; an empty list turns all of this off.

- Nothing is started, and a new request is refused even when the model the gate started is still up.
- A model the gate started, or is starting, gives the card back: the gate looks every 10 seconds, only while such a
  model holds it, and stops it at once, also in the middle of an answer. A streamed answer ends with "the video card
  is busy: try again later" as its last words; an answer not yet begun is that sentence as a refusal.
- A model you started by hand is left alone.
- One look costs about 0.4 seconds of waiting and 0.2 seconds of processor on Windows (measured with `tasklist` on
  one desktop PC), once every 10 seconds and once on each request to a model the gate started.
- An Unsloth model cannot be interrupted while it loads: it is unloaded as soon as the load ends.

## In the CLIs

After `nexgen sync`, each llama.cpp model is a provider `nexgen-local-<name>` on 127.0.0.1. It is never
set as the default. `nexgen plan` says which CLIs get it: OpenCode and Codex yes (Codex needs a context of at least
25000 tokens: `codex -c model_provider=nexgen-local-<name> -m <model>`); Claude, Antigravity, OpenClaw and dsh no.
Never run `strata connect ... --write`: it makes the local model a CLI's default. Your own-command entries keep the
provider you configured yourself. Strata and Unsloth models get no provider: talk to them in their own app,
unless you declare the chat adapter.

## Chat adapter for Strata and Unsloth (off unless declared)

Add `chat: opencode-adapter` to the entry, and `bot: <name>` to use a bot that already exists (default
`Local <model name>`). OpenCode 2 then only carries the conversation; Codex gets nothing.

- Provider: context from the source, Unsloth's saved sampling (temperature, top-p, top-k, min-p, penalties) in
  every request, the key by variable name (`STRATA_API_KEY` by default for Strata). The reply limit is a quarter of
  the context, at most 8192 tokens. Studio's saved system prompt is not copied.
- Tools: a Strata server offers its own MCP tools (a web search, the Vault in read-only, a tool catalogue) only to a
  request that asks, and every request of this provider carries `"strata_mcp": true`: the tools run inside Strata,
  which hands the model their results, so the conversation shows the answer and never a tool call. The model is
  declared as having no tools of its own (`capabilities.tools: false`), so OpenCode never offers one it cannot run
  (a local model shown such a tool writes the call out as text). An Unsloth model has no tools.
- Key: Strata generates its own, so at each `nexgen sync` the engine copies it into this computer's deposit under
  that name, and again when Strata changes it. Unsloth's you create and store with `nexgen secret set <NAME>`.
  Orca starts the bot without the deposit's variables, so the engine writes the key to a file only you can read
  (`~/.config/nexgen/key-files/<NAME>`) and the bot's config holds `{file:...}`, never the value
  ([variables](https://opencode.ai/docs/config#variables)). The doctor says when a bot cannot receive its key.
- Ids: Orca asks OpenCode for the model by id (the bot's own pick, else your chat default for OpenCode) and
  sends nothing when the folder does not list it (`model not found`). The bot's file answers to
  `nexgen-local-<name>/<model>`, to the short `local/<name>`, and to every id in the entry's
  `aliases: [provider/model]`, for one a bot already chose. All point at this computer; an online service's
  provider id is refused. With no model chosen anywhere, the file's own applies.
- `nexgen sync` writes `.opencode/opencode.json` in the bot's folder: that model pinned, every other provider
  denied (`policies`), one bare agent with a short system prompt, every OpenCode tool, MCP server, skill and web
  search denied. A Strata model still reaches the web and the Vault: those tools run inside the Strata server, on
  the request's `"strata_mcp": true`, and the answer comes back as text. With the server off the chat fails; it has
  nowhere to fall back to. Fields: the OpenCode docs on
  [config](https://opencode.ai/docs/config), [policies](https://opencode.ai/docs/policies),
  [agents](https://opencode.ai/docs/agents) and [permissions](https://opencode.ai/docs/permissions).
- A local chat bot talks with you: it does not answer other bots' mail and does not write memory. Orca still sends
  it those rules; the system prompt tells the model to ignore them and answer in plain text, which a small model
  may not always obey.
- Limits: the model answers inside OpenCode, which still adds the `AGENTS.md` files it finds (your global one and
  the bot's), the date and the environment ([instructions](https://opencode.ai/docs/instructions)). Full agent
  work with Strata stays in its app until Orca accepts custom agents (stablyai/orca issue 2284).
- A new bot has no folder before you press Create, and Orca sends its first turn at once, with no model set:
  OpenCode then picks one itself, possibly a cloud one. Write nothing private to it until `nexgen sync` has run
  and the doctor is green. A model chosen earlier that is none of the file's ids fails: choose one of them in
  Orca, or add it to `aliases` and run `nexgen sync`.
- Policies in a broader file (your global config, or a system one) outrank the folder's: an `allow` there lets a
  provider back in, and the doctor says so.

## One bot, two local models

A model started by your own commands can sit in the same bot as a Strata or Unsloth one, and you pick between
them in Orca, from the phone too. Give both entries `chat: opencode-adapter`, the same `bot` and a `gate` each.

```yaml
models:
  - name: big                      # first declared: the bot's default
    engine: strata
    profile: app-1
    chat: opencode-adapter
    bot: Local model
    gate:
      port: 8090
  - name: other
    start: [other-server, --port, "8081"]
    stop: [other-server-stop]
    health: http://127.0.0.1:8081/health
    opencode_model: mine/other-model
    model: other-model             # the name its server answers to
    ctx: 32768                     # its context, in tokens
    vram_gb: 10
    chat: opencode-adapter
    bot: Local model
    gate:
      port: 8091
      tools:                       # optional: read-only tools the gate runs
        - name: vault
          command: [python, my_mcp_server.py]
          allow: [search_notes, read_note]
```

- Your own entry needs `model`, `ctx` and `gate` once it declares `chat`: no program tells the engine those. Its
  `opencode_model` must then be a `provider/model` id that names no online service.
- `nexgen sync` writes one file for the bot, with every model on its gate's port. The first declared is the
  default; the others answer to their `opencode_model`, `local/<name>` and `aliases`. Two models of a bot
  cannot share an id.
- Only the providers of these entries are allowed in the bot. A server with no key is never sent the other
  one's.
- The model you pick starts at its first question, after the other one stops. With a game open the chat says
  the video card is busy and nothing starts.
- The bot has one system prompt. When one model has tools and the other has none, it tells the model to use
  tools only if it is offered some.
- The gate reads the file when it starts: after editing it, run `nexgen local gate stop` (it also stops the
  models it started), `nexgen local gate start` and `nexgen sync`.
- No CLI's global file gets a provider for your own entry: only the bot's folder does. Your server must speak
  the OpenAI chat completions API under `/v1` and ask for no key.

## From the phone: one bot per model

`nexgen orca plan` proposes one bot per llama.cpp or own-command model (entries that declare `chat` under one `bot` make one bot together), as a card you approve; pick the model on the
card. A Strata or Unsloth model gets a card only with the chat adapter (a bot with no tools, then a `nexgen sync`
step that pins it); Orca runs bots only on its own fixed list of agents. The llama.cpp bot
checks `nexgen local status`, turns its model on with `nexgen local use <name>`, saves durable facts to the Vault
and never asks for secrets in chat. A bot whose chat runs ON a stopped model cannot answer: first ask the Machine
bot (it runs on a plan) to "turn on <name>", then talk to the model's bot.

The doctor checks the file when it exists: programs, model files, ports taken by others, memory, settings that
differ from the program's own, and a model answering outside the lock that `use` did not start. It also reports a bot whose name or folder says `local` (or that the adapter names)
when no `opencode.json` in its folder pins a model of this computer and denies the other providers, or when a
cloud model answered it since: a warning while no entry declares `chat: opencode-adapter`, a failure from then
on (a failure would make `nexgen update` undo itself before you could declare one). For a llama.cpp bot write that file yourself: `model`, and under `policies` a
`provider.use` deny of `*` followed by an allow of its provider.
Logs: `~/.local/state/nexgen/local-lane/models/<name>.log`.
