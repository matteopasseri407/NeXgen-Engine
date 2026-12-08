# Keys and passwords

🇮🇹 [Italiano](it/secrets.md)

Some servers need a key (an API token, a password). The engine keeps those keys in one place, encrypted, and hands
them to the assistants and servers that need them. You type a key once; nobody else ever sees it.

## What it does

- The store is a file in your Vault, `99-SECRETS/secrets.yaml.age`, encrypted with [age](https://age-encryption.org)
  for every machine you enrolled. Install the `age` program once (`winget install FiloSottile.age`, `brew install age`,
  `apt install age`).
- Each machine has its own key, in `~/.config/nexgen/secrets/`, owner-only and never in git.
- After every change the engine writes `~/.config/nexgen/secrets.env` (owner-only). The servers the engine starts, the
  timers and OpenCode's own key files read it from there; a key that is not declared by a server is not loaded.
- To use the same keys on another machine, publish with `nexgen vault push` and sync there: the file travels
  encrypted, and `nexgen secret list` on a machine that already reads it adds the new one.

## The four commands

- `nexgen secret status`: which keys the servers need and this machine lacks, by name; configuration variables (not secrets) are listed apart, each with the command that provides it, or said to have none.
- `nexgen secret set <NAME>`: asks for the value at the keyboard, hidden. `--this-host` keeps it on this machine only.
- `nexgen secret remove <NAME>`: takes it out. `--revoked` says the key is dead, so it can never be stored again.
- `nexgen secret list`: the names stored, never a value.

`--json` gives one JSON object; `--dry-run` shows what `set` and `remove` would do and changes nothing.

**If you already had a manager in your Vault** (`03-INFRA/scripts/nexgen-secrets.py`):
- The old name `nexgen-secrets` keeps launching that one, untouched, so your scripts keep working; `nexgen secret` is always the engine's.
- Without a manager of your own, `nexgen-secrets` goes to the engine's, and `set-host`, `rename` and `doctor` still answer; `get` and `set-oauth` do not (a stored value is never printed), and say what to use.
- The deposit is the same file under the same machine key: the engine reads what your manager wrote, with no conversion.

## What a bot can and cannot do

A bot can run `status` and `list`, tell you which key is missing and which command adds it, and run `set` or `remove`
with `--dry-run`. A bot cannot give `set` a value: the value is read only from a keyboard, never from an argument,
an environment variable or a pipe, so it is not in the process list or in the chat. Without a keyboard `set` stops
and says to run the command at the machine. Nothing here prints a value, a part of one, or its length.
