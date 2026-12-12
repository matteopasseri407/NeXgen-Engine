# Updating

🇮🇹 [Italiano](it/updating.md)

Three kinds of things get updated: the engine, the skills and servers made by other people, and your own notes. Each
one moves in its own way, and nothing changes behind your back except the small, safe updates described below.

## The engine

```bash
nexgen update --check     # looks, changes nothing, says if a newer release exists
nexgen update --yes       # updates; add --json for a bot
```

`--check` prints what would change. `--yes` is your yes: without it, and without a terminal to answer on, the command
stops at once and prints the line to type. It never waits for a keyboard that is not there.

An update runs in numbered steps ("3/6 Installing v4.0.0...") and each step has its own time limit. It checks the
signature of the release first, compares the doctor before and after, and runs one at a time on a computer. If a step
fails or runs out of time, it goes back to the version that worked and says which step and what to do. An update cut
off in the middle (terminal closed, power cut) is repaired by the next run. `nexgen update --target v4.0.0` asks for a
specific release. The hourly check applies patch releases by itself; bigger ones wait for you.

## Skills and servers made by other people

```bash
nexgen skills update --check      # what is out of date, and what waits for you
nexgen skills update              # moves what is safe, says what happened
nexgen mcp update                 # the same, for MCP servers
```

Both never ask a question. What is safe moves by itself: identical files, small text changes, a patch version. What
could do more, such as a new script, a new hook or a big version jump, waits and is listed with its reason.

| You want | Command |
|---|---|
| See what a waiting update would change | `nexgen skills update --show <name>` |
| Accept it, after you said yes | `nexgen skills update --approve <name>` |
| Go back to the version before | `nexgen skills update --undo <name>` |

Use `nexgen mcp update` instead for servers. An approval never lifts a sign of tampering: a commit that cannot be
reached, rewritten history, a link or an executable file inside a skill. Those stay refused, with the reason.
Before and after moving anything the doctor is compared: if something got worse, the pins go back and the item is
listed as put back. After an update the pins are published to your other computers (`nexgen vault push` does the
same by hand). `nexgen info` shows who owns each item, and `nexgen thirdparty status` says what each one needs.

## Your own notes

Your notes and your profile are never touched by an update. They live in your Vault, in Git, and move to your other
computers with `nexgen vault push`.

## Your agent CLIs and a headless Orca server

The optional night pass updates the agent CLIs this computer runs: Claude Code, Codex, OpenCode and Gemini through
their npm package, Antigravity through its own `agy update`. On Linux it also updates an Orca server installed under a
systemd user unit. Each CLI is updated and then asked for `--version`; a CLI that no longer answers is put back on the
version it had, and a broken one never stops the others. An installation by Homebrew or by the CLI's own installer is
reported with the command you run, and is not moved.

```bash
nexgen nightly on             # at 04:00 local time; off until you ask
nexgen nightly status         # is it on, and how did the last run go
nexgen nightly run --check    # look only: what would move, change nothing
nexgen nightly run            # run it now
nexgen nightly off
```

The pass runs in a fixed order: agent CLIs first, then the Orca server, then `nexgen vault dream --dry-run`, which
only saves proposals. On Windows a CLI that is still running is left for the next night, because npm cannot replace a
file Windows holds open; Linux and macOS update it anyway and say it was in use. Antigravity updates itself, so a
dry run reports it as unverifiable instead of inventing a version. The Orca update downloads the released
`stablyai/orca` server package, checks its sha256, restarts the unit, and puts the previous unit back when the new
server does not report itself ready at the new version. The desktop app has its own updater and is never touched: no
server unit, no update.

The schedule uses what the engine already uses: systemd user units on Linux, a hidden scheduled task on Windows.
macOS has neither, and `nexgen nightly on` says so: run `nexgen nightly run` from your own scheduler there. The last
run is kept in the engine state, and `nexgen doctor` shows a warning with one command when it failed or went back.

## Going back

- The engine goes back by itself when an update fails. To try a release again, name it with `--target`.
- A third-party skill or server goes back with `--undo <name>`.
- Your notes are in Git: every change can be seen and undone.

## Good to know

- `nexgen sync` never updates anything. It applies what the Vault already says.
- A newer version is not an approved update: `nexgen info` counts what moved, the guardian decides what is safe.
- On a computer with your servers on it (`nexgen deploy`), the details are in [upgrade.md](upgrade.md).
