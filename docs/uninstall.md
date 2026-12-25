# Uninstall

🇮🇹 [Italiano](it/uninstall.md)

```bash
nexgen uninstall        # shows what would go and what stays
nexgen uninstall --yes  # does it
```

It removes what the engine wrote on this computer, for every assistant: commands, state and its Python environment,
skill links and copies, hooks, its connectors and lines in your configuration files, systemd units, Windows scheduled
tasks and sign-in scripts. A file it only added to goes back to your text, with the permissions it had. An
interrupted run is finished by running `nexgen uninstall --yes` again. After a run that finished, the command answers
`command not found`: that is correct, because the command itself is one of the things removed.

**Stays on purpose, and the command names it:**

- your Vault: notes, secrets, profile, and anything not committed in it. Delete the folder yourself if you want to;
- a script or folder of the engine that you changed, or an installed engine holding commits or a stash that exist
  nowhere else: it is yours now;
- a safety copy that may hold something your file no longer has;
- the agent's browser profile, because it holds your logins, and files of yours an update set aside;
- a scheduled task Windows refuses to delete, with the administrator command for it.

**Not covered yet.** On Windows, remove these by hand if you have them: the server address set by a multi-machine
setup, and the identity used for notifications.

```powershell
reg delete HKCU\Environment /v VAULT_LIBRARY_URL /f
reg delete HKCU\Software\Classes\AppUserModelId\NeXgen.Engine /f
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\NeXgen Engine.lnk"
```

Connectors you started with Docker here or on a server keep running: `nexgen stack down` stops the local ones (run it
first), and on a server use `docker compose down` in each folder under `03-INFRA/deploy/`.
