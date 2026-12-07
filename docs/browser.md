# The browser

🇮🇹 [Italiano](it/browser.md)

The agent works in your own Chrome, in front of you. It does not start a browser of its own and it opens no debug
port. The manifest runs Playwright's MCP server in extension mode:
`npx -y @playwright/mcp@0.0.86 --extension --background --no-webmcp`.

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
`agent-chrome` launcher and the task by itself. The old debug profile folder stays on disk: delete it if you want
the space back, nothing reads it. Log in again in your own Chrome if you only had the sessions in the debug profile.

## A server with no screen

The extension needs a Chrome window, so there is nothing to attach to. Leave the browser module off, or run
Playwright's own isolated browser, which has no extension and no access to your accounts:
`npx -y @playwright/mcp@0.0.86 --headless --isolated`. Use it only for read-only, anonymous work.
