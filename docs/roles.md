# Machine roles

🇮🇹 [Italiano](it/roles.md)

A machine is either the always-on **server** or a **workstation**. The engine installs the same way on both
(`sh install.sh`, or `.\install.ps1` on Windows); the role only tells it two things.

| Role | What it means |
|---|---|
| `server` | The machine that stays on. Its checkout of the Vault is a reader: `nexgen pull` only fast-forwards it, anything local is parked on a `quarantine/diverged-*` branch, and `vault-push` refuses to publish from it. Notes are written through `vault-library`, which owns the worktree that publishes. `nexgen deploy` rebuilds the Vault stack only here. |
| `workstation` | Any PC you work on. It commits and publishes its own Vault changes. |

## Record the role

```bash
nexgen role                    # what this machine recorded, and where
nexgen role set server         # the always-on machine
nexgen role set workstation    # any other PC
```

The role is written to the machine's own state (`<state dir>/nexgen/role.json`), never inside the Vault: a pull that makes
the clone read-only would otherwise revert it. A machine with nothing recorded says so and stays exactly as it was.
Machines configured before the record existed are still recognised by the `machines` line of the user profile.
