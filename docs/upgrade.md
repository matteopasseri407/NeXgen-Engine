# Updating the engine: the details

The short version for a person is [updating.md](updating.md). This page is the reference.

🇮🇹 [Italiano](it/upgrade.md)

This guide covers Git installations. If you installed the package with `uv` or `pipx`, update it through that package
manager: `nexgen update` needs an engine Git checkout.

One clone, such as `~/KnowledgeVault`, can hold both the engine code and your private data. A split installation keeps
them in separate clones, selected by `AGENT_ENGINE_ROOT` and `AGENT_VAULT_DATA`. The updater handles both, and a split
installation records its engine version in `99-INDEX/ENGINE-PIN.txt`.

## Why track your version at all

Your data (manifests, instructions, skills) is written against a known engine behaviour. Pulling whatever is newest on
`main` every time would change your running setup without you deciding it should. The `VERSION` file in your clone,
which `cat VERSION` prints, is the version you actually run; move it only when you choose to.

## Checking whether an upgrade is available

`nexgen upgrades`, equivalent to `nexgen update --check`, works on both topologies: it fetches `origin`'s tags,
read-only, and reports whether a released tag newer than your `VERSION` exists. Check mode leaves the installed version
untouched. The scheduled heartbeat separately attempts unattended updates within the patch-release ceiling.
`nexgen doctor` checks alignment; the upgrade command is what tells you about a newer release.

To check by hand:

```bash
cd ~/KnowledgeVault   # or wherever you cloned it
git fetch --tags origin
git tag --merged origin/main --sort=-v:refname | head -1   # latest released tag
cat VERSION                                                  # the version you're actually running
```

If the latest tag is newer than `VERSION`, an upgrade is available.

## Channels

Development builds are for people who work on the engine. The default is `stable`, which follows released tags of
`main`. An installation opens `nightly` or `beta` in its own private config (`update.allow_channels: [nightly, beta]`
in `sync/remotes.yaml`) and remembers the choice with `nexgen update --channel nightly`. `nightly` follows the tip of
`developer` only when it is signed and its CI gates (leak scan, Linux suite, fast Windows gate) are green on that
commit. `beta` follows only the newest signed commit the full nightly suite has proved on Windows and Linux.

## Update notices

The engine no longer prints an update prompt in your shell or at login. `nexgen update --check` says whether a newer release exists, and the hourly heartbeat applies patch releases by itself and tells you through the megaphone when an update was refused or rolled back. A shell hook or boot task that an older engine left behind calls a command that now does nothing, so it is harmless; delete it when you like.

## Upgrading

The normal path is the cross-platform command the MULTI provisioner installs:

```bash
nexgen update --check
nexgen update
```

(Historical name, still installed and still working: `nexgen-update`.)

The first command fetches released tags and prints the changelog without moving the branch or changing installed files.
The second repeats the checks, shows the merge, provision and doctor plan, and asks for confirmation. Notes, settings
and files you have not saved do not stop it and are not touched. It stops only when you changed an engine file that the
new version changes too: it names the file and tells you to move your copy out of the folder and run it again. `nexgen update --yes` is the explicit confirmation (and
the only one a bot or a script has: without `--yes` and without a terminal the command stops at once with exit code 2
and the line to type; it never waits for a keyboard). `--json` prints one object on stdout, while the numbered steps
("3/6 Installing v4.0.0...") go to stderr. Each step has its own time limit, and `NEXGEN_UPDATE_TIMEOUT_SCALE=3` makes
all of them three times longer. Only one update runs at a time on a machine: a second one exits at once (code 75) and
names the process that holds the lock. An update cut off in the middle is finished by the next run, with what you wrote in the meantime, and
`nexgen doctor` names the version and the command until then. Beyond that, `nexgen update --unattended` additionally refuses any jump larger than a patch-level release. A
maintainer machine can raise that to minor releases with `nexgen update --set-unattended-ceiling minor`, stored in this
machine's state directory; `patch` puts it back. A major release is never taken unattended.

It discovers the data root in this order: `AGENT_VAULT_DATA`, `KNOWLEDGE_VAULT_PATH`, then `~/KnowledgeVault` when that
default is a Git checkout. If none exists, it keeps the engine checkout as the data root. It uses a fast-forward for a
separate consumer engine. In the default single clone it allows a normal merge commit, so private data commits stay on
the attached branch. When a split data clone already has `99-INDEX/ENGINE-PIN.txt`, the command commits only that
mechanical pin through `nexgen vault push` (historical name `vault-push`) before provisioning. It then looks up and runs
the `agent-sync` launcher (`agent-sync apply`, the historical name `nexgen sync` also answers to), compares the doctor
before and after, and never stashes, resets or rolls back user work on its own.

In a separate data clone it first fast-forwards the Vault to what other computers published. A Vault that cannot reach
its remote, or that has commits of its own while the remote has others, stops the update before anything is installed
and says what to run. A pin the remote refuses is reported with git's own reason and taken back, commit and file.

Before merging, it verifies the release tag's signature against the signers pinned in the copy you already have
installed (see [SECURITY.md](../SECURITY.md)). A wrong signature, or one by a key that copy does not pin, stops the
update in every mode with exit `70`. A release it cannot verify at all, because there is no signature or no verification
tool on the machine, installs anyway with one plain line saying so, in every mode including `--unattended`: a machine
that cannot check still needs its updates, and a question the installer cannot evaluate would only teach people to
confirm blindly. `nexgen doctor` says when `gpg` is missing and how to install it. The merge waits for a running sync to finish instead of merging underneath it.

If the update fails after the engine moved, it goes back to the version that was working and restores the engine pin,
in every mode. What you saved or wrote during the update comes along: saved notes are put back on top of the old
version, and `refs/nexgen/before-rollback` keeps the history it left. `--unattended` also remembers the release as rejected so the next heartbeat does not
retry it every hour, and raises an alert. Run `nexgen update --target <version>` yourself to try that release again.
Exit codes: `70` refused for its signature, `71` failed and was undone, `72` failed and could not be undone:
`nexgen update --yes` repairs it.

### The engine's own Python environment

`mcp` is a core dependency: the MCP servers run on it, and the system `python3` usually does not have it. For a checkout the guard therefore provisions an
environment of its own, `~/.local/share/nexgen-engine/runtime`, outside every git tree so it never makes the checkout
dirty, from the dependency list in `pyproject.toml`. The launchers use it as soon as it has been provisioned and
verified, and fall back to any suitable Python until then, so the guard and the doctor still need nothing but PyYAML.
`nexgen runtime check` says whether the interpreter you are running can import everything, `nexgen runtime ensure`
creates or repairs the environment by hand, and `nexgen doctor` reports a missing library as broken with that command. A
package install is its own environment and is only verified. When `uv` is on `PATH` that environment is built by it, with
`uv venv` and `uv pip install`; otherwise the engine creates it with `python -m venv` and fills it with pip, and both
routes end at the same stamp and the same import check.

An update that adds a dependency needs nothing from you. The first command of the new tree that runs in that
environment and finds a declared library missing installs the dependency list into it and runs itself again, so the
update that brings 3.0 (filelock, psutil and tomlkit are new) installs them on its way, and a fresh install builds the
environment whenever any declared library is missing, not only PyYAML. A jump to a new major version is never taken
unattended: run `nexgen update` once from a terminal, where you see the plan and answer the confirmation.

The manual sequence below remains the recovery path for MINIMAL installs and for the one bootstrap upgrade from a
version that predates the command.

1. Read `CHANGELOG.md` for the versions between your current `VERSION` and the one you are moving to. Pay attention to
   `### Changed` and `### Removed`; `### Added` is always safe.
2. Make sure your working tree is clean (`git status`). Your own vault content, such as `01-NOTES/`, `02-PROJECTS/`,
   `99-INDEX/USER-PROFILE.md` and `03-INFRA/agent-universal-layer/skills/skills.manifest.yaml`, lives as ordinary
   commits in the same clone, so commit or stash anything in progress before moving the ref.
3. Fetch and bring in the target tag:
   ```bash
   git fetch --tags origin
   git merge vX.Y.Z
   ```
   Prefer `merge` over `git checkout vX.Y.Z`: a bare checkout detaches `HEAD` and leaves your local commits on `main`,
   your notes and your profile, stranded off the branch. A merge keeps them on `main` and asks you to resolve a
   conflict only if the new engine version and one of your edits touched the same file, which should not happen if you
   keep customization in your own data (notes, manifests, `USER-PROFILE.md`) instead of hand-editing engine scripts.
4. Run a provisioning pass and check the result.
   - MULTI profile:
     ```bash
     nexgen sync
     nexgen doctor --strict --summary
     ```
     (Historical names, still working: `agent-sync apply`, `agent-doctor --strict --summary`.)
     `nexgen sync` first proves that the data branch is fresh against the authoritative remote declared in
     `03-INFRA/agent-universal-layer/sync/remotes.yaml`. It then validates the configuration contract before writing a
     generated CLI file. Unsafe Git states and invalid configuration stop the sync. See [sync-contract.md](sync-contract.md).
   - MINIMAL profile: there is no `nexgen sync` or `nexgen doctor` to run, since MINIMAL never installs them.
     Diagnostics are visual: open the CLI you configured and confirm it still loads `AGENTS.md`, still mounts the MCP
     servers you expect and still sees your skills.
5. If `nexgen doctor` reports new `FAIL`s that were not there before the upgrade (MULTI), or your CLI stops behaving
   as it did (MINIMAL), something in the new version does not fit your setup. Go back to the commit the engine was on
   before the update: `nexgen update --json` reports it as `previous_commit` (`rollback_command` is always empty: no
   single command goes back without dropping what you saved since). By hand it is
   `git -C <engine folder> reset --keep <commit before the update>`, which leaves unsaved work alone. Do not use a release tag there: the tag does not
   contain the commits you made yourself, and the reset would drop them. The reset also drops any commit made after the
   update, so copy aside what you wrote since. Then run `nexgen sync`: the reset puts the files back, and only the sync
   puts the machine back (skill links, assistant files). Then report what broke.

   **Going back after the jump from 3.4.0 to 4.0.** The 3.4.0 updater runs that jump and prints no way back, so find the
   commit yourself:
   ```bash
   git -C <engine folder> reflog -20
   ```
   Take the commit on the line right under `merge v4.0.0`, then:
   ```bash
   git -C <engine folder> reset --keep <that commit>
   nexgen sync
   nexgen doctor --summary
   ```

## If you run a Cloud-Server install, the server follows the engine by itself

Everything above upgrades the machine you typed it on. The containers under `03-INFRA/deploy/` (the `vault-mcp` write
door that `vault-library` speaks to, n8n) run on the server, and they used to keep running the code they
were built from while the engine moved on. Three things now keep the two halves together.

**The image says what built it.** `nexgen deploy vault-mcp` builds the container with the engine commit baked in, and
the service publishes that short commit on its unauthenticated health route. Nothing else is published there.

**`nexgen doctor` measures the gap.** On any machine that declares the server role or a Cloud-Server install it prints a
`deploy.alignment` line comparing three commits: this engine's, the one recorded in `99-INDEX/ENGINE-PIN.txt` for the
fleet, and the one the deployed `vault-mcp` reports. They agree and the line is green. A server built from another
commit is a failure naming both commits and the single command that fixes it:

```bash
# on the server
nexgen deploy vault-mcp
```

**An update on the server redeploys the stack it moved.** After a successful `nexgen update` on a machine with the server
role, if the release changed `03-INFRA/deploy/vault-mcp` the command rebuilds that one service and probes it, unattended
updates included, because on a headless VPS the timer is the path that updates the engine. An update that did not touch
the stack restarts nothing. The rebuild runs *before* the update's final doctor check, so a server never stays half-new: a
rebuild that fails puts its own container back on the image that worked and the update is undone as a whole.

The deploy is the same command by hand, and it is written to be un-watched. It backs up the current source, keeps the
running image tagged as `<image>-pre-deploy`, rebuilds **only** the `vault-mcp` service, and then asks the rebuilt server
the two MCP calls a client makes (the handshake and the tool list). If that probe fails, it puts the previous image back,
restores the saved source, and exits non-zero saying so. A rebuild is a restart of the write door: notes are committed per
write so nothing in flight is lost, but an in-progress tool call fails. Deploy when you are not mid-session.

One thing remains manual, and the doctor says so instead of pretending otherwise. n8n has no probe that
reports its commit, so a release touching it is still signalled by `CHANGELOG.md` and deployed by re-running
`bootstrap-vps.sh`; and a server whose container was built from a copy of the source outside the checkout names that
directory once with `NEXGEN_VAULT_MCP_SRC`, which the deploy refreshes from the engine tree on every run.
That copy (also given as `--source <folder>`) keeps its own compose file: the source goes to the build context the file
declares, the `.env` beside the file is used when there is one, and the deploy fails when the server then reports
another commit, or none, than the one just built. A compose file of your own therefore has to pass the
`NEXGEN_ENGINE_COMMIT` build argument.

A Local-Only install has none of this: no VPS, no `deploy/`, nothing to upgrade twice.

## If you run Local-Full, your Docker stack is a second install too

The same drift risk applies one machine closer to home. In Local-Full mode the same connectors under
`03-INFRA/deploy/` run on this machine's own Docker instead of a VPS, started with `nexgen stack up`. A `nexgen sync` or
`nexgen update` here upgrades the engine code and the CLI configuration, but does not restart or redeploy the running
containers, and `nexgen doctor` stays silent about them: `nexgen deploy` is the server's command, and a workstation
restarts its own stack with `nexgen stack up`, which re-applies the current compose definitions. Watch `CHANGELOG.md` for
anything mentioning `deploy/`, then run it. `nexgen stack status` shows what is actually running.

## Manifest and skill-manifest fields

The MCP manifest and the skills manifest are read tolerantly: an engine upgrade that adds a new optional field to
either schema needs no action from you, because an older reader on either side ignores a key it does not recognise
instead of rejecting the document (see [sync-contract.md](sync-contract.md), "Configuration gate"). There is no separate
automatic data-migration mechanism beyond that tolerance today. If a release ever needs a genuine reshape of an
existing field, `CHANGELOG.md` will say so explicitly and give the manual steps.

## When a module retires

A module can leave the catalog in a release. Firecrawl did: the connector is the vendor's cloud API now, with your own
key, so there is nothing left to place. The derivation ignores a `modules.state.yaml` entry whose module is no longer in
the catalog, and `nexgen doctor` reports it once, as a warning, with the module name. Drop that line from
`03-INFRA/agent-universal-layer/modules.state.yaml` when you see it; nothing else depends on it. A retired connector's
server also disappears from the rendered CLI configs on the next sync, and its key is simply not needed any more.

## What never happens automatically

- Your `VERSION` never moves by itself.
- `nexgen sync`, `nexgen guard` and `nexgen doctor` never `git pull` or `git checkout` your clone.
- Your clone never publishes engine code back upstream. GitHub repository controls and CI apply to maintainers
  publishing changes, not to normal private vault usage.

## MCP package pins

The engine runs local MCP packages through exact `npx` versions. The pins live in
`03-INFRA/agent-universal-layer/mcp/manifest.yaml`, with the Antigravity HTTP bridge pinned in
`nexgen_core/renderer.py`.

Do not replace a pin with `latest`. Test one package update in a disposable setup, run the engine checks, then publish
the engine change. If the new package causes a regression, roll your clone back to the previous tag as described above.

## Skills and servers made by others

`nexgen skills update [name...]` and `nexgen mcp update [name...]` look at upstream now, apply every update the
guardian cleared, and print what happened: what moved (from, to), what waits for a person with the exact command that
moves it, what the publisher withdrew, what was put back and why, and whether the other machines were given the
change. They never ask a question, so a bot in a chat can run them. `--json` prints the same summary as JSON,
`--check` only looks and writes nothing, `--show <name>` prints what would change for one item (versions, files,
lines and the text of the change), `--approve <name>` also applies a held item after a person said yes (and records who,
when and from which version to which), and `--undo <name>` takes an item back to the version before its last update.
`bump` still works, hidden, as the same command.

An approval lifts a hold that asks for a read: a touched script, a bigger diff, a minor or major version. It never
lifts what points at tampering: an unreachable commit, rewritten history, a link or an executable file inside the
skill, a new script or hook wiring. That stays refused, with the reason, and is edited by hand if you still want it.

The hourly watch does the same for what the guardian cleared (`auto` and `batch`), and writes the same summary into
`third-party-last-update.json` next to the other state files; `nexgen info --json` and the doctor read it. One setting,
`NEXGEN_THIRDPARTY_AUTO`, chooses what moves by itself: `all` (the default), `auto` (only byte-identical changes) or
`off`. It never notifies; whoever asks reads the summary. After an update the two manifests are published through the
same route as `nexgen vault push`, so the other machines receive the pin; `NEXGEN_THIRDPARTY_PUBLISH=0` switches that
off. If publishing fails, the update stays and the summary says `published: false` and how to finish.

Before and after moving pins the doctor checks about skills and MCP are photographed: if one got worse, every pin goes
back and the item is listed as put back, and it is not retried until a person approves it.

For MCP servers it does one thing more before keeping the change: it starts each server whose pin moved, exactly as
the CLIs would, and checks that it lists tools. If one does not work, every pin goes back where it was and the CLIs'
configurations are regenerated from the old ones; nothing is committed. Behind the gateway, a server that is only
missing a credential in this session does not count against the update.
### What updates by itself, what waits for you

Every third-party item follows one of five paths, and `nexgen thirdparty status` prints, one line per item, which one
applies to it, the version it is pinned to, the newest one upstream, when that was last checked, and the exact
command that moves it. Ask that command before asking anything else.

| Policy it prints | What it means | How it moves |
| --- | --- | --- |
| `moves by itself` | The bytes are identical between the old pin and the new one, so nothing can change. | The hourly watch raises it and commits. Nothing to do. |
| `waits for your yes` | Prose only, a descendant commit, or an npm patch: safe-shaped and small. | `nexgen skills update` / `nexgen mcp update`; the hourly watch applies it too unless `NEXGEN_THIRDPARTY_AUTO` says otherwise. |
| `needs a look first` | A new script, a hook touched, a minor or major version, a rewritten history, or a version its publisher withdrew. | Read it with `update --show <name>`, then `update --approve <name>`. A tampering sign is refused even then: edit the pin in the file the line names. |
| `by hand, where it runs` | A component inside a module: the n8n image. | Replace it where it runs, after trying it. The engine never rewrites these. |
| `floating, no pin` | An `npx` server with no `package@version`, or an endpoint somebody else serves (`mcp.vercel.com`). | It already changes without anyone deciding. Served by its owner, or pin a version to take that back. |

Three things that surprise people:

- **Nothing updates on `nexgen sync`.** The sync materializes the pin written in the manifest. A pinned skill or
  server is byte-identical before and after a sync, whatever upstream published in the meantime.
- **A newer version is not an approved update.** The dependency watch only says that something moved; the guardian
  decides whether the move is boring. `nexgen info` counts what moved, so its number can be larger than the number of
  things waiting for you.
- **`nexgen skills update` doing nothing is an answer, not a failure.** It lists what stays held and the command for
  each, and `nexgen thirdparty status` says what each item needs.

`nexgen doctor` carries one line for all of it: how many updates are cleared and waiting for a yes (with the command
that applies them), or how many need a look. It is never red because of a pending update, and `doctor -v` prints it.

### Where those mechanics come from

The engine decides what governs an item and keeps the manifest; the mechanics of a given source are increasingly
somebody else's, and that is deliberate: a maintained project that owns installing one kind of thing will notice a
change upstream before this engine does.

- **A github skill** is fetched by the [`skills` CLI](https://github.com/vercel-labs/skills) (MIT, pinned to
  npm `skills@1.8.1`) when Node is installed: it resolves the commit in the manifest and downloads that one skill
  folder instead of the whole repository, and the folder it leaves is the one the engine copies into the library. The
  integrity check is the tool's own `skills-lock.json`, which must name the pinned commit and a content hash, or the
  bytes are refused. A machine without Node clones the repository at the pin, exactly as before; a tool that is absent,
  fails or answers with another commit costs nothing, because the clone follows. The tool's `update` is not used: it
  moves its own installs and its own agent directories, so it would be a second writer of the same bytes. The mover
  stays `nexgen skills update`.
- **A plugin** belongs to the harness that installed it, and the engine reports it instead of copying the update:
  `nexgen thirdparty status` ends with the plugins Claude Code, Codex and Antigravity report through their own
  `plugin list --json`, each with the command that moves it (`claude plugin update <plugin>`,
  `codex plugin marketplace upgrade`, `agy plugin install <plugin>`). Nothing there is ever run by the engine.
- **The version of an MCP server** is read from npm and from nowhere else. The official MCP registry was measured
  against it and refused: it trails npm (one publisher's server was fourteen releases behind), and two of the servers
  this machine pins are not listed under their package name at all, so reading it would have hidden the releases the
  watch exists to report.

## Release packages

What a tagged, signed release publishes, what runs on its own, and what needs a maintainer decision. Every claim below
is enforced by a workflow step or stated as a gap.

### Published on every release (no secrets needed)

Every tag produces three assets:

- `nexgen_engine-X.Y.Z.tar.gz`, the sdist that pipx and uv install
- `nexgen_engine-X.Y.Z-py3-none-any.whl`, the wheel
- `SHA256SUMS`, the sha256 of every asset, so any installer can verify

These are the only byte source for the downstream channels: the Homebrew formula points at the sdist asset and carries
its sha256, and PyPI receives the same files. One artifact, one hash, verified everywhere.

### Homebrew tap (automatic, needs one-time setup)

The workflow step "Update the Homebrew tap" runs on every release and pushes a generated `Formula/nexgen.rb` to
`matteopasseri407/homebrew-nexgen`. It is gated on the `HOMEBREW_TAP_TOKEN` secret: until that secret exists, the step
shows as a visible skip and does not fail the release.

One-time setup:

1. Create the public repository `homebrew-nexgen` (empty is fine; it only carries generated formulae).
2. Create a fine-grained token scoped to that repository with `contents: read/write` only, and register it as the repo
   secret `HOMEBREW_TAP_TOKEN` on NeXgen-Engine.
3. The next signed release generates the formula and pushes it. The generator is
   `03-INFRA/scripts/release_packages.py`, which pins every dependency the package declares (runtime ones and the
   build backend) as a Homebrew resource, at the digest PyPI states at build time.
4. Known gap: the formula carries the declared dependencies, not their transitive closure, which Homebrew usually
   resolves with `brew update-python-resources`. Nobody has installed from the tap yet, because the workflow step is a
   skip until the token exists.

Then: `brew install matteopasseri407/nexgen/nexgen`.

### PyPI (automatic, needs one-time setup)

Register a PyPI API token as the repo secret `PYPI_API_TOKEN`, and the "Publish to PyPI" step uploads the same sdist
and wheel on every release. Until then `uv tool install nexgen-engine` resolves to nothing, which is why the README
installs from the git URL.

### Maintainer machines

Some commands publish the engine instead of using it: `nexgen release ...`, the leak gate of the engine's own
repository, the discipline hooks of that repository, and any private tool the engine launches. They run only on a
machine registered as maintainer, and a registration is two facts, neither of them in this repository:

- `maintainer: true` in the installation's private config, `sync/remotes.yaml` in the Vault, the file the
  update-channel gate already reads.
- a git signing key this machine would sign with (`git config user.signingkey`, or the key its keyring signs with),
  listed in `03-INFRA/agent-universal-layer/trust/release-signers.txt`.

`nexgen maintainer status` says which half is missing; `nexgen maintainer register` writes the flag into that private
config and leaves it uncommitted, so publishing it is a separate `nexgen vault push`. The flag on its own authorises
nothing: without a listed key the installation is not a maintainer, and every gated command says so in one line.
Everything a person needs stays outside this gate, the discipline workflow in their own projects included.

**This is not a security boundary.** What stops a stranger is GitHub's own permissions: `main` is protected and
requires the checks to pass, release tags must be signed, and the owner is the only collaborator. The registration
keeps the publisher's tools out of the way of an installation that has no use for them; a machine that set the flag
without a listed key would still have nothing to push, tag or release with.

### Windows: what exists, what is a decision

- `install.ps1 -Check` in the repo root is the Windows path today, versioned with the repo.
- Authenticode signing is a known gap: it needs a code-signing certificate (an OV one costs roughly 100 to 400 € a
  year, an EV one more) and a personal decision about which identity signs. Nothing in the repo pretends to be signed
  until that happens.
- `winget` and `scoop` manifests need a real installer artifact (a portable exe or an MSI), not a Python sdist. That
  is a packaging decision, PyInstaller single file or MSI, deliberately not made here.
