# The browser

🇮🇹 [Italiano](it/browser.md)

The agent works in your own Chrome, in front of you. It does not start a browser of its own and it opens no debug
port. Add Playwright to your private manifest with `nexgen mcp add`:
`nexgen mcp add playwright --command npx --args=-y --args=@playwright/mcp@0.0.86 --args=--extension --args=--background --args=--no-webmcp --eager`.

## How it works

- The Playwright Extension, installed in your Chrome, is the only door. Nothing else can drive the browser.
- The first time an agent opens the browser, a page asks you to approve the connection and to choose what it may use:
  one tab group, or some tabs. Choose nothing and it gets a new blank tab.
- An agent reaches only the tabs it owns: the ones you chose, the ones it opened and the ones you drag into its group.
  Several agents can be connected at once, each with its own tabs.
- It can read browser-wide data such as cookies. It cannot change browser-wide state: adding or clearing cookies and
  granting permissions are refused.
- `--no-webmcp` keeps a web page from registering tools for the agent.

## Once per computer

1. Install "Playwright Extension" from the Chrome Web Store, in the Chrome profile you use.
2. Ask the agent to open a page and approve the connection when the page asks.
3. Optional: open the extension, "Manage clients", copy the token and save it as `PLAYWRIGHT_MCP_EXTENSION_TOKEN`
   in your secrets. With it you stop approving every time. The token belongs to one browser profile.

`nexgen doctor` reminds you of this on a machine with a screen while the token is not set. Chrome must already be
running: `--background` does not start it.

## If you used the old way

The old way started a separate Chrome on port 9222 with a profile of its own. It is gone, with `agent-chrome`,
`nexgen tool chrome`, the Windows task "NeXgen Agent Chrome" and the Playwright wrapper. The next sync removes the
`agent-chrome` launcher and the task by itself. On Linux your menu entries that ran `agent-chrome` (Chrome, web apps)
are rewritten to start Chrome with that same profile and no debug port, with a copy of each beside it; `nexgen doctor`
names the ones it could not decide. The old debug profile folder stays on disk: those entries still use it, so delete
it only if none of yours does. Log in again in your own Chrome if you only had the sessions in the debug profile.

## A server with no screen

The extension needs a Chrome window, so on a server there is nothing to attach to. The browser mode belongs to
each computer; the shared manifest stays as it is.

```sh
nexgen browser mode                 # say the mode of this computer
nexgen browser mode headless        # Playwright's own browser, no screen
nexgen browser mode off             # no browser on this computer
nexgen browser mode extension       # your own Chrome again (the default)
```

`--dry-run` previews and `--json` answers with one object. A change aligns the assistants at once; restart the
sessions that are already open.

`headless` runs `npx -y @playwright/mcp@0.0.86 --no-webmcp --headless --browser chromium --isolated`. The profile
stays in memory: no extension, none of your accounts, nothing kept after the browser closes. Download the browser
once with `npx -y @playwright/mcp@0.0.86 install-browser chromium`; if system libraries are missing, add
`--with-deps` (it needs administrator rights). On Linux, Playwright runs this build without Chromium's sandbox, so
keep it to pages you have a reason to trust.

On a Linux with neither `DISPLAY` nor `WAYLAND_DISPLAY`, `nexgen init` and the update from 3.4.0 choose `headless`
and say so in one line. A choice already recorded is never changed. `nexgen doctor` names the command on a computer
without a screen that is still on `extension`.

### Staying signed in

```sh
nexgen browser mode headless --persistent
```

The profile is then kept in `browser-profile` inside the engine's state folder (`~/.local/state` by default), so
the agent stays signed in to the sites where it signed in. Read this before using it:

- Whoever can read that folder can reuse those sessions. On a server without a keyring, assume the cookies are not
  protected by encryption.
- Every agent on this computer that has the browser can act with those sessions, and a page that tricks the agent
  can use them too. Sign in with an account made for the agent, never with your own main one.
- One browser at a time can use the folder: a second agent gets an error until the first one closes it.
- Going back to `headless` without `--persistent`, or to `off`, leaves the folder on disk. Delete it to drop the
  sessions.
